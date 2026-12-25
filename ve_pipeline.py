#!/usr/bin/env python3
import os, sys, json, time, sqlite3, argparse, subprocess
from datetime import datetime, timedelta

from ve.db import connect
import ve.db as _ve_db

BASE = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.environ.get('DB_PATH', os.path.join(BASE, 'voice_express.db'))

PUBLISH_STEPS = [
    ('Build artifacts',      've_maintenance.py', [],           False),
    ('Prune reader ebooks',  've_prune.py',       ['--apply'],  False),
    ('Rebuild emag',         've-push.py',        [],           True),
    ('Rebuild newsstand',    'librarize.py',      [],           True),
    ('Upload files',         've_b2.py',          [],           True),
]
DRY_STEPS = [
    ('Preview prune',        've_prune.py',       [],            False),
]

LOCK_PATH = os.path.join(BASE, '.ve_pipeline.lock')

# mirror repos
SITE_REPOS = [('emag', 'emag'), ('Newsstand', 'voiceexpressstand')]
GITHUB_FILE_LIMIT = 100 * 1024 * 1024


def acquire_lock():
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            with open(LOCK_PATH, encoding='utf-8') as fh:
                holder = fh.read().strip()
        except OSError:
            holder = ''
        return False, holder
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write(f'pid {os.getpid()} since {datetime.now().isoformat()}')
    return True, ''


def release_lock():
    try:
        os.remove(LOCK_PATH)
    except OSError:
        pass


def _run(name, script, argv, on_log):
    path = os.path.join(BASE, script)
    if not os.path.exists(path):
        on_log(f'!! {script} not found -- skipping {name}')
        return False, -1
    on_log(f'$ python {script}' + (' ' + ' '.join(argv) if argv else ''))
    try:
        proc = subprocess.Popen(
            [sys.executable, '-u', script, *argv], cwd=BASE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, encoding='utf-8', errors='replace')
    except Exception as e:
        on_log(f'!! could not start {script}: {e}')
        return False, -1
    for line in proc.stdout:
        on_log(line.rstrip())
    code = proc.wait()
    if code != 0:
        on_log(f'!! {script} exited {code}')
    return code == 0, code


def _chain(steps, on_log):
    started = time.time()
    out = {'ok': True, 'steps': [], 'started_at': datetime.now().isoformat()}
    for name, script, argv, hard in steps:
        t0 = time.time()
        on_log(f'--- {name} ---')
        ok, code = _run(name, script, argv, on_log)
        out['steps'].append({'name': name, 'script': script, 'ok': ok,
                             'exit_code': code, 'seconds': round(time.time() - t0, 1)})
        if not ok:
            out['ok'] = False
            if hard:
                on_log(f'** stopping: "{name}" failed and the rest depends on it')
                break
            on_log(f'** "{name}" failed -- continuing, the sites can still be '
                   'rebuilt from the database as it stands')
    out['seconds'] = round(time.time() - started, 1)
    on_log(f'== {"done" if out["ok"] else "finished with errors"} '
           f'in {out["seconds"]}s ==')
    return out


def queue_counts():
    out = {'ebook_requests': {}, 'comments': {}, 'newsletter_subscribers': 0}
    db = connect(DATABASE)
    try:
        if _table_exists(db, 'ebook_requests'):
            out['ebook_requests'] = {r[0] or '': r[1] for r in db.execute(
                'SELECT status, COUNT(*) FROM ebook_requests GROUP BY status')}
        if _table_exists(db, 'comments'):
            out['comments'] = {r[0] or '': r[1] for r in db.execute(
                'SELECT status, COUNT(*) FROM comments GROUP BY status')}
        if _table_exists(db, 'newsletter_subscribers'):
            out['newsletter_subscribers'] = db.execute(
                'SELECT COUNT(*) FROM newsletter_subscribers').fetchone()[0]
    finally:
        db.close()
    return out


def publish_dry(on_log=print):
    tally = {'would_prune': 0}

    def counting(line):
        if 'would prune #' in line:
            tally['would_prune'] += 1
        on_log(line)

    out = _chain(DRY_STEPS, counting)
    out['dry_run'] = True
    out['counts'] = {**queue_counts(), **tally}
    return out


def publish(on_log=print, dry_run=False):
    if dry_run:
        return publish_dry(on_log)
    out = _chain(PUBLISH_STEPS, on_log)
    built = {s['script'] for s in out['steps'] if s['ok']}
    if not all(script in built for _, script, _, hard in PUBLISH_STEPS if hard):
        on_log('** sites not uploaded: rebuild failed')
        return out
    up = upload(on_log)
    out['ok'] = out['ok'] and up['ok']
    out['sites'] = up['sites']
    out['steps'].append({'name': 'Upload sites', 'script': 'git', 'ok': up['ok'],
                         'exit_code': 0 if up['ok'] else 1, 'seconds': up['seconds']})
    out['seconds'] = round(out['seconds'] + up['seconds'], 1)
    return out


def _git(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL,
                          env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})


def site_status():
    out = []
    for name, folder in SITE_REPOS:
        repo = os.path.join(BASE, folder)
        row = {'name': name, 'folder': folder, 'ok': os.path.isdir(os.path.join(repo, '.git'))}
        if row['ok']:
            changed = [ln for ln in _git(repo, 'status', '--porcelain').stdout.splitlines() if ln.strip()]
            ahead = _git(repo, 'rev-list', '--count', '@{u}..HEAD').stdout.strip()
            last = _git(repo, 'log', '-1', '--format=%cI\t%s').stdout.strip().split('\t')
            row.update(changed=len(changed), ahead=int(ahead) if ahead.isdigit() else 0,
                       last_at=last[0] if last and last[0] else None,
                       last_msg=last[1] if len(last) > 1 else '',
                       remote=_git(repo, 'remote', 'get-url', 'origin').stdout.strip())
        out.append(row)
    return out


def _too_big(repo):
    big = []
    for ln in _git(repo, 'status', '--porcelain', '-z', '-uall').stdout.split('\0'):
        path = ln[3:] if len(ln) > 3 else ''
        full_path = os.path.join(repo, path)
        if path and os.path.isfile(full_path) and os.path.getsize(full_path) >= GITHUB_FILE_LIMIT:
            big.append(f'{path} ({os.path.getsize(full_path) // (1024 * 1024)} MB)')
    return big


def upload(on_log=print, dry_run=False):
    started = time.time()
    out = {'ok': True, 'steps': [], 'started_at': datetime.now().isoformat(), 'sites': []}
    stamp = datetime.now().strftime('%Y-%m-%d')
    for name, folder in SITE_REPOS:
        repo = os.path.join(BASE, folder)
        on_log(f'--- {name} ---')
        if not os.path.isdir(os.path.join(repo, '.git')):
            on_log(f'!! {folder} is not a git repo -- skipping')
            out['ok'] = False
            continue
        changed = [ln for ln in _git(repo, 'status', '--porcelain').stdout.splitlines() if ln.strip()]
        ahead = _git(repo, 'rev-list', '--count', '@{u}..HEAD').stdout.strip()
        ahead = int(ahead) if ahead.isdigit() else 0
        big = _too_big(repo)
        out['sites'].append({'name': name, 'changed': len(changed), 'ahead': ahead, 'too_big': big})
        on_log(f'{len(changed)} changed files, {ahead} commits not uploaded')
        for b in big:
            on_log(f'!! over GitHub\'s 100 MB limit: {b}')
        if dry_run:
            for ln in changed[:40]:
                on_log('  ' + ln)
            if len(changed) > 40:
                on_log(f'  … {len(changed) - 40} more')
            continue
        if big:
            on_log(f'** not uploading {name}: shrink or remove the files above first')
            out['ok'] = False
            continue
        if changed:
            on_log(f'$ git add . && git commit -m "{stamp}"')
            a = _git(repo, 'add', '.')
            if a.returncode != 0:
                on_log('!! add failed: ' + a.stderr.strip())
                out['ok'] = False
                continue
            c = _git(repo, 'commit', '-m', stamp)
            if c.returncode != 0:
                on_log('!! commit failed: ' + (c.stderr.strip() or c.stdout.strip()))
                out['ok'] = False
                continue
        elif not ahead:
            on_log('nothing to upload')
            continue
        on_log('$ git push')
        p = _git(repo, 'push')
        for ln in (p.stderr or p.stdout).strip().splitlines():
            on_log(ln)
        if p.returncode != 0:
            on_log(f'!! push failed for {name}')
            out['ok'] = False
    out['seconds'] = round(time.time() - started, 1)
    out['dry_run'] = dry_run
    on_log(f'== {"done" if out["ok"] else "finished with errors"} in {out["seconds"]}s ==')
    return out



def _table_exists(db, name):
    return bool(db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                           "AND name=?", [name]).fetchone())


def analytics(days=30):
    db = _ve_db.connect(DATABASE)
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    out = {'days': days, 'generated_at': datetime.utcnow().isoformat(),
           'limits': [
               'The emag logs no reads or downloads -- traffic covers the Newsstand only.',
               'Likes are a running total with no timestamps, so they cannot be plotted.',
               'Activity rows carry a title but no article id; content joins are by title.',
               'Hearts are never written to accounts; they appear as via=hearts activity.',
           ]}

    def q1(sql, args=()):
        r = db.execute(sql, args).fetchone()
        return (r[0] if r and r[0] is not None else 0)

    try:
        out['totals'] = {
            'articles':     q1("SELECT COUNT(*) FROM articles WHERE status='published'"),
            'comments':     q1("SELECT COUNT(*) FROM comments"),
            'letters':      q1("SELECT COUNT(*) FROM letters"),
            'subscribers':  q1("SELECT COUNT(*) FROM newsletter_subscribers")
                            if _table_exists(db, 'newsletter_subscribers') else 0,
            'messages':     q1("SELECT COUNT(*) FROM site_messages")
                            if _table_exists(db, 'site_messages') else 0,
            'readers':      q1("SELECT COUNT(*) FROM newsstand_accounts")
                            if _table_exists(db, 'newsstand_accounts') else 0,
            'annotations':  q1("SELECT COUNT(*) FROM sheet_annotations")
                            if _table_exists(db, 'sheet_annotations') else 0,
            'publications': q1("SELECT COUNT(*) FROM publications"),
            'likes_total':  q1("SELECT SUM(count) FROM article_likes"),
        }

        out['queues'] = {
            'pending_comments': q1("SELECT COUNT(*) FROM comments WHERE status='pending'"),
            'open_letters':     q1("SELECT COUNT(*) FROM letters WHERE status='open'"),
            'unanswered_letters': q1(
                "SELECT COUNT(*) FROM letters l WHERE l.status='open' AND NOT EXISTS "
                "(SELECT 1 FROM letter_messages m WHERE m.letter_id=l.id AND m.sender<>'guest')"),
        }
        if _table_exists(db, 'ebook_requests'):
            out['queues']['ebooks_built'] = q1(
                "SELECT COUNT(*) FROM ebook_requests WHERE status='built'")
            out['queues']['ebooks_failed'] = q1(
                "SELECT COUNT(*) FROM ebook_requests WHERE status='failed'")

        out['activity'] = {'by_kind': [], 'by_day': [], 'top_titles': [],
                           'revenue': [], 'readers': 0}
        if _table_exists(db, 'site_activity'):
            out['activity']['by_kind'] = [dict(r) for r in db.execute(
                "SELECT kind, COUNT(*) AS n FROM site_activity WHERE occurred_at >= ? "
                "GROUP BY kind ORDER BY n DESC", [since])]
            out['activity']['by_day'] = [dict(r) for r in db.execute(
                "SELECT substr(occurred_at,1,10) AS day, COUNT(*) AS n FROM site_activity "
                "WHERE occurred_at >= ? GROUP BY day ORDER BY day", [since])]
            out['activity']['top_titles'] = [dict(r) for r in db.execute(
                "SELECT COALESCE(NULLIF(title,''),'(untitled)') AS title, kind, COUNT(*) AS n "
                "FROM site_activity WHERE occurred_at >= ? AND kind IN ('read','download') "
                "GROUP BY title, kind ORDER BY n DESC LIMIT 12", [since])]
            out['activity']['revenue'] = [dict(r) for r in db.execute(
                "SELECT COALESCE(NULLIF(via,''),'(unknown)') AS via, currency, "
                "COUNT(*) AS taps, SUM(amount) AS total FROM site_activity "
                "WHERE kind='pay' AND occurred_at >= ? GROUP BY via, currency "
                "ORDER BY total DESC", [since])]
            out['activity']['readers'] = q1(
                "SELECT COUNT(DISTINCT username) FROM site_activity "
                "WHERE occurred_at >= ? AND username IS NOT NULL AND TRIM(username) <> ''",
                [since])

        out['top_commented'] = [dict(r) for r in db.execute(
            "SELECT a.id, a.title, COUNT(c.id) AS n FROM comments c "
            "JOIN articles a ON a.id = c.article_id "
            "WHERE c.status='approved' GROUP BY a.id ORDER BY n DESC LIMIT 10")]
        out['top_liked'] = [dict(r) for r in db.execute(
            "SELECT a.id, a.title, l.count AS n FROM article_likes l "
            "JOIN articles a ON a.id = l.article_id ORDER BY l.count DESC LIMIT 10")]
    finally:
        db.close()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('action', choices=['publish', 'upload', 'analytics'])
    ap.add_argument('--days', type=int, default=30, help='analytics window')
    ap.add_argument('--dry-run', action='store_true',
                    help='publish/upload: preview only, no writes, no mail, no deletes')
    args = ap.parse_args()

    if args.dry_run and args.action not in ('publish', 'upload'):
        ap.error('--dry-run applies to publish and upload')
    if args.action == 'analytics':
        print(json.dumps(analytics(args.days), indent=2, default=str))
        return 0
    if args.dry_run:
        res = upload(dry_run=True) if args.action == 'upload' else publish_dry()
        print(json.dumps(res, indent=2, default=str))
        return 0 if res['ok'] else 1
    got, holder = acquire_lock()
    if not got:
        print(f'another pipeline run holds {LOCK_PATH} ({holder}); '
              'delete the file if that run is gone', file=sys.stderr)
        return 3
    try:
        res = {'publish': publish, 'upload': upload}[args.action]()
    finally:
        release_lock()
    return 0 if res['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
