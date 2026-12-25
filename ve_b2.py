#!/usr/bin/env python3
"""static/{uploads,media,publications} + static/_web/uploads -> b2. new/changed only."""
import os, sys, json, hashlib, mimetypes, argparse, time, urllib.parse
import requests

import ve  # .env
import ve.paths as P

STATE = os.path.join(P.ROOT, '.ve_b2_state.json')
WEB_UPLOADS = os.path.join(P.ROOT, 'static', '_web', 'uploads')


def dirs():
    return [(P.uploads_path(), 'uploads'), (P.media_path(), 'media'),
            (P.publications_path(), 'publications'), (WEB_UPLOADS, 'web/uploads')]


def log(m):
    print(f'[b2] {m}', flush=True)


def local_files():
    for root, prefix in dirs():
        if not os.path.isdir(root):
            continue
        for fn in sorted(os.listdir(root)):
            p = os.path.join(root, fn)
            if fn.startswith(('.', '_cache')) or not os.path.isfile(p) or fn.endswith('.tmp'):
                continue
            yield f'{prefix}/{fn}', p


def sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


class B2:
    def __init__(self):
        kid, key = os.environ.get('B2_KEY_ID'), os.environ.get('B2_APP_KEY')
        self.bucket = os.environ.get('B2_BUCKET')
        if not (kid and key and self.bucket):
            log('B2_* not in .env -- skipped')
            raise SystemExit(0)
        r = requests.get('https://api.backblazeb2.com/b2api/v3/b2_authorize_account',
                         auth=(kid, key), timeout=30)
        r.raise_for_status()
        a = r.json()
        st = a['apiInfo']['storageApi']
        self.api, self.tok = st['apiUrl'], a['authorizationToken']
        self.bucket_id = st.get('bucketId') or self._bucket_id()
        self.up = None

    def _post(self, op, body):
        r = requests.post(f'{self.api}/b2api/v3/{op}', json=body,
                          headers={'Authorization': self.tok}, timeout=60)
        r.raise_for_status()
        return r.json()

    def _bucket_id(self):
        b = self._post('b2_list_buckets', {'accountId': '', 'bucketName': self.bucket})
        return b['buckets'][0]['bucketId']

    def remote(self):
        """key -> sha1"""
        out, start = {}, None
        while True:
            body = {'bucketId': self.bucket_id, 'maxFileCount': 10000}
            if start:
                body['startFileName'] = start
            r = self._post('b2_list_file_names', body)
            for f in r['files']:
                out[f['fileName']] = (f.get('contentSha1') or '').replace('unverified:', '')
            start = r.get('nextFileName')
            if not start:
                return out

    def put(self, key, path, digest):
        ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        for attempt in range(4):
            if not self.up:
                self.up = self._post('b2_get_upload_url', {'bucketId': self.bucket_id})
            try:
                with open(path, 'rb') as f:
                    r = requests.post(self.up['uploadUrl'], data=f, timeout=600, headers={
                        'Authorization': self.up['authorizationToken'],
                        'X-Bz-File-Name': urllib.parse.quote(key, safe='/'),
                        'Content-Type': ctype,
                        'Content-Length': str(os.path.getsize(path)),
                        'X-Bz-Content-Sha1': digest})
                if r.status_code == 200:
                    return
                log(f'  ! {key}: {r.status_code} {r.text[:120]}')
            except requests.RequestException as e:
                log(f'  ! {key}: {e}')
            self.up = None
            time.sleep(2 * (attempt + 1))
        raise RuntimeError(f'upload failed: {key}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    try:
        state = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    b2 = B2()
    rem = b2.remote()
    todo, n, size = [], 0, 0
    for key, p in local_files():
        st = os.stat(p)
        sig = [st.st_size, int(st.st_mtime)]
        cached = state.get(key)
        digest = cached[2] if cached and cached[:2] == sig else sha1(p)
        state[key] = sig + [digest]
        n += 1
        if rem.get(key) != digest:
            todo.append((key, p, digest))
            size += st.st_size
    log(f'{n} local, {len(rem)} in bucket, {len(todo)} to upload ({size / 1e6:.1f} MB)')
    if args.dry_run:
        for k, _, _ in todo[:40]:
            log('  ' + k)
        return
    done = 0
    try:
        for i, (key, p, digest) in enumerate(todo, 1):
            b2.put(key, p, digest)
            done += 1
            if i % 25 == 0 or i == len(todo):
                log(f'  {i}/{len(todo)}')
    finally:
        with open(STATE, 'w', encoding='utf-8') as f:
            json.dump(state, f)
    log(f'done: {done} uploaded')


if __name__ == '__main__':
    main()
