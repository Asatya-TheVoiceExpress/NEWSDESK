#!/usr/bin/env python3
from __future__ import annotations
import json
import os
import sys
import threading
import uuid
from datetime import datetime

from flask import Flask, jsonify, request, render_template_string

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
sys.path.insert(0, ROOT)

import ve_pipeline
from ve.db import connect
from ve import desk_kit


def _load_config():
    with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as fh:
        cfg = json.load(fh)
    if cfg.get('db_path') and not os.path.isabs(cfg['db_path']):
        cfg['db_path'] = os.path.normpath(os.path.join(BASE, cfg['db_path']))
    return cfg


CFG = _load_config()
DB_PATH = os.environ.get('DB_PATH') or CFG['db_path']
app = Flask(__name__)

_JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()
_ACTIVE: str | None = None

ACTIONS = {'publish': ve_pipeline.publish,
           'upload': ve_pipeline.upload}


def _start(action, dry=False):
    global _ACTIVE
    with _LOCK:
        if _ACTIVE and _JOBS.get(_ACTIVE, {}).get('status') == 'running':
            return None, {'id': _ACTIVE, 'error': 'a job is already running'}
        if not dry:
            got, holder = ve_pipeline.acquire_lock()
            if not got:
                return None, {'id': None, 'error': 'another pipeline run holds '
                              '.ve_pipeline.lock (' + holder + ') -- wait for it, '
                              'or delete the file if that run is gone'}
        job_id = uuid.uuid4().hex[:12]
        job = {'id': job_id, 'action': action, 'dry': dry, 'status': 'running', 'lines': [],
               'started_at': datetime.now().isoformat(), 'result': None}
        _JOBS[job_id] = job
        _ACTIVE = job_id

    def work():
        try:
            fn = ACTIONS[action]
            emit = lambda ln: job['lines'].append(ln)
            job['result'] = fn(emit, dry_run=True) if dry else fn(emit)
            job['status'] = 'done' if job['result'].get('ok') else 'failed'
        except Exception as e:
            job['lines'].append(f'!! {type(e).__name__}: {e}')
            job['status'] = 'failed'
        finally:
            job['ended_at'] = datetime.now().isoformat()
            if not dry:
                ve_pipeline.release_lock()

    threading.Thread(target=work, daemon=True).start()
    return job, None


@app.route('/api/run/<action>', methods=['POST'])
def run_action(action):
    if action not in ACTIONS:
        return jsonify({'error': f'unknown action {action}'}), 400
    dry = request.args.get('dry') == '1'
    job, busy = _start(action, dry)
    if job is None:
        return jsonify({'error': busy['error'], 'job_id': busy['id']}), 409
    return jsonify({'job_id': job['id']})


@app.route('/api/sites')
def api_sites():
    return jsonify(ve_pipeline.site_status())


@app.route('/api/jobs/<job_id>')
def job_status(job_id):
    job = _JOBS.get(job_id)
    if not job:
        return jsonify({'error': 'no such job'}), 404
    since = int(request.args.get('since', 0))
    return jsonify({'id': job['id'], 'action': job['action'], 'dry': job.get('dry', False),
                    'status': job['status'],
                    'lines': job['lines'][since:], 'total': len(job['lines']),
                    'result': job['result']})


@app.route('/api/jobs')
def jobs_recent():
    out = [{'id': j['id'], 'action': j['action'], 'status': j['status'],
            'started_at': j['started_at'],
            'seconds': (j.get('result') or {}).get('seconds')}
           for j in _JOBS.values()]
    return jsonify(sorted(out, key=lambda j: j['started_at'], reverse=True)[:15])


def get_db():
    return connect(DB_PATH)


@app.route('/api/analytics')
def api_analytics():
    days = min(max(int(request.args.get('days', 30)), 1), 3650)
    return jsonify(ve_pipeline.analytics(days))


@app.route('/api/queues')
def api_queues():
    db = get_db()
    tools = CFG.get('tools', {})
    try:
        def rows(sql, args=()):
            return [dict(r) for r in db.execute(sql, args)]

        out = {'comments': rows(
            "SELECT c.id, c.display_name, c.status, c.created_at, "
            "substr(c.content,1,120) AS excerpt, a.title AS article "
            "FROM comments c LEFT JOIN articles a ON a.id=c.article_id "
            "WHERE c.status='pending' ORDER BY c.created_at DESC LIMIT 50")}

        out['letters'] = rows(
            "SELECT l.id, l.guest_name, l.subject, l.created_at FROM letters l "
            "WHERE l.status='open' AND NOT EXISTS (SELECT 1 FROM letter_messages m "
            "WHERE m.letter_id=l.id AND m.sender<>'guest') "
            "ORDER BY l.created_at DESC LIMIT 50")

        out['ebooks'] = []
        if db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                      "AND name='ebook_requests'").fetchone():
            out['ebooks'] = rows(
                "SELECT id, title, requester_name, username, status, publication_id, "
                "error, built_at FROM ebook_requests ORDER BY id DESC LIMIT 50")
        out['tools'] = tools
        return jsonify(out)
    finally:
        db.close()


@app.route('/api/subscribers.csv')
def subscribers_csv():
    db = get_db()
    try:
        rows = db.execute('SELECT email, subscribed_at FROM newsletter_subscribers '
                          'ORDER BY subscribed_at DESC').fetchall()
        body = 'email,subscribed_at\n' + '\n'.join(
            f'"{r["email"]}","{r["subscribed_at"] or ""}"' for r in rows)
        return app.response_class(body, mimetype='text/csv', headers={
            'Content-Disposition': 'attachment; filename=ve-subscribers.csv'})
    finally:
        db.close()


@app.route('/')
def index():
    return render_template_string(INDEX_HTML, tools=json.dumps(CFG.get('tools', {})),
                                  kit_css=desk_kit.KIT_CSS, theme_js=desk_kit.THEME_JS,
                                  topbar=desk_kit.topbar('newsroom', 'Newsroom', '<nav class="kit-tabs" id="tabs"></nav>'))


INDEX_HTML = r'''<!doctype html><html><head><meta charset="utf-8">
<title>Newsroom</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>{{ theme_js|safe }}</script>
<style>{{ kit_css|safe }}
main{padding:1.2rem 1.4rem;max-width:72rem}
.tb{display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:1rem;align-items:center}
.cards{display:flex;flex-wrap:wrap;gap:0;margin-bottom:1.4rem;border:var(--rt)}
.card{padding:.6rem 1rem;min-width:9rem;border-right:var(--rt)}
.card b{display:block;font-family:var(--fm);font-size:1.4rem;line-height:1.2;font-weight:400}
.card span{color:var(--g600)}
.card.alert b{color:var(--bad)}
.card a{display:block;margin-top:.2rem}
table{margin-bottom:1rem}
.bar{background:var(--ink);height:.5rem;display:block}
.sec{margin:1.6rem 0 .5rem;font-size:1.05rem;border-bottom:var(--rule);padding-bottom:.25rem}
details.limits{border:var(--rt);padding:.4rem .8rem;margin-bottom:1rem;color:var(--g700)}
details.limits summary{cursor:pointer;color:var(--g600)}
.panel{border:var(--rule);box-shadow:var(--sh);padding:.8rem 1rem;margin:0 0 1rem}
.panel h3{font-size:1rem;margin-bottom:.4rem}
.panel table{margin:.2rem 0 .8rem}
.sites{margin:0 0 1rem}
.sites td.bad{color:var(--bad)}
</style></head>
<body class="desk">
{{ topbar|safe }}
<main id="view"></main>
<script>
const TOOLS = {{ tools|safe }};
const $ = s => document.querySelector(s);
const el = (t,c,x) => { const n=document.createElement(t); if(c)n.className=c; if(x!=null)n.textContent=x; return n; };
async function j(u,o){ const r=await fetch(u,o); if(!r.ok&&r.status!==409) throw new Error(await r.text()); return r.json(); }
const num = n => (n==null?'--':Number(n).toLocaleString());
const fmt = d => { if(!d) return ''; const t=new Date(d); return isNaN(t)?String(d).slice(0,16):t.toLocaleString(); };

let TAB='run', poll=null, seen=0, jobId=null;

function drawLinks(){ return;
  const box=$('#links'); box.textContent='';
  const names={desk_editor:'Desk Editor',social_manager:'Social Manager',columnroom:'Columnroom',dtp:'dtp'};
  Object.entries(TOOLS).forEach(([k,url])=>{
    const a=el('a',null,names[k]||k); a.href=url; a.target='_blank'; box.appendChild(a);
  });
  const r=el('a',null,'Reader site'); r.href='http://localhost:5000'; r.target='_blank'; box.appendChild(r);
}
function drawTabs(){
  const box=$('#tabs'); box.textContent='';
  [['run','Run'],['queues','Queues'],['analytics','Analytics']].forEach(([k,label])=>{
    const b=el('button',TAB===k?'is-on':'',label);
    b.onclick=()=>{ TAB=k; drawTabs(); draw(); };
    box.appendChild(b);
  });
}

function runView(){
  const v=$('#view'); v.textContent='';
  const tb=el('div','tb');
  const mk=(id,label,cls)=>{ const b=el('button',cls||'',label); b.id=id; tb.appendChild(b); return b; };
  const bP=mk('bP','Push to sites','primary');
  const bU=mk('bU','Upload sites');
  const status=el('span','hint'); tb.appendChild(status);
  v.appendChild(tb);
  const sites=el('div','sites'); sites.id='sites'; v.appendChild(sites); drawSites();
  const panel=el('div','panel'); panel.id='panel'; panel.hidden=true; v.appendChild(panel);
  const log=el('div','log'); log.id='log'; log.hidden=true; v.appendChild(log);

  const all=[bP,bU];
  const start = async (action,dry)=>{
    all.forEach(b=>b.disabled=true);
    panel.hidden=true; panel.textContent='';
    log.hidden=false; log.textContent=''; seen=0;
    status.textContent='Starting…';
    try{
      const r=await j('/api/run/'+action+(dry?'?dry=1':''),{method:'POST'});
      if(r.error){ status.textContent=r.error; all.forEach(b=>b.disabled=false); return; }
      jobId=r.job_id;
      watch(status,all,dry?(d)=>preview(action,d):null);
    }catch(e){ status.textContent='failed: '+e.message; all.forEach(b=>b.disabled=false); }
  };
  const preview = (action,d)=>{
    panel.textContent=''; panel.hidden=false;
    const res=d.result||{}, c=res.counts;
    if(action==='upload'){
      const S=res.sites||[];
      panel.appendChild(el('h3',null,'Upload sites'));
      panel.appendChild(table(['Site','Changed files','Commits waiting','Too big'],
        S.map(x=>[x.name,{n:x.changed},{n:x.ahead},(x.too_big||[]).length?x.too_big.join(', '):'—'])));
      if(!S.some(x=>x.changed||x.ahead)){ panel.appendChild(el('p','hint','Nothing to upload')); return; }
      return confirmRow(action);
    }
    if(!c){ panel.appendChild(el('p',null,'Preview failed. Nothing was changed.')); return; }
    const st=o=>Object.keys(o||{}).length?Object.entries(o).map(([k,n])=>n+' '+(k||'(none)')).join(', '):'none';
    panel.appendChild(el('h3',null,'Push to sites'));
    panel.appendChild(table(['Step','Count'],[
      ['Reader ebooks deleted',{n:c.would_prune}],
      ['Rebuild emag and Newsstand','yes']]));
    panel.appendChild(el('p','hint',`Ebook requests: ${st(c.ebook_requests)} · Comments: ${st(c.comments)} · Subscribers: ${num(c.newsletter_subscribers)}`));
    confirmRow(action);
  };
  const confirmRow = action=>{
    const row=el('div','tb');
    const ok=el('button','primary','Run'); ok.id='bConfirm';
    const no=el('button',null,'Cancel'); no.id='bCancel';
    ok.onclick=()=>{ start(action,false); };
    no.onclick=()=>{ panel.hidden=true; panel.textContent=''; status.textContent='Cancelled'; };
    row.appendChild(ok); row.appendChild(no); panel.appendChild(row);
  };
  bP.onclick=()=>start('publish',true);
  bU.onclick=()=>start('upload',true);
  if(jobId) watch(status,all);
}
async function drawSites(){
  const box=$('#sites'); if(!box) return;
  let S; try{ S=await j('/api/sites'); }catch(e){ return; }
  box.textContent='';
  const t=table(['Site','Changed files','Commits waiting','Last upload'],
    S.map(x=>x.ok?[x.name,{n:x.changed},{n:x.ahead},fmt(x.last_at)]:[x.name,'not a git repo','','']));
  box.appendChild(t);
}
function watch(status,btns,onDone){
  clearInterval(poll);
  const log=$('#log'); if(log) log.hidden=false;
  poll=setInterval(async ()=>{
    let d; try{ d=await j(`/api/jobs/${jobId}?since=${seen}`); }catch(e){ return; }
    seen=d.total;
    const box=$('#log'); if(!box) return;
    const atEnd = box.scrollTop+box.clientHeight >= box.scrollHeight-30;
    d.lines.forEach(line=>{
      const cls = line.startsWith('---')?'step' : line.startsWith('!!')||line.startsWith('**')?'err'
                : line.startsWith('$')?'cmd' : '';
      const s=el('span',cls,line+'\n'); box.appendChild(s);
    });
    if(atEnd) box.scrollTop=box.scrollHeight;
    if(status) status.textContent = d.status==='running' ? 'Running…'
      : d.status==='done' ? 'Done' : 'Finished with errors';
    if(d.status!=='running'){
      clearInterval(poll); poll=null; jobId=null;
      (btns||[]).forEach(b=>b.disabled=false);
      drawSites();
      if(onDone) onDone(d);
    }
  },900);
}

async function analyticsView(){
  const v=$('#view'); v.textContent=''; v.appendChild(el('p','hint','Loading…'));
  let d; try{ d=await j('/api/analytics?days=90'); }catch(e){ v.textContent='Failed: '+e.message; return; }
  v.textContent='';
  const cards=el('div','cards');
  const T=d.totals||{};
  [['Articles',T.articles],['Publications',T.publications],['Readers',T.readers],
   ['Comments',T.comments],['Letters',T.letters],['Subscribers',T.subscribers],
   ['Likes',T.likes_total],['Messages',T.messages]].forEach(([k,n])=>{
    const c=el('div','card'); c.appendChild(el('b',null,num(n))); c.appendChild(el('span',null,k)); cards.appendChild(c);
  });
  v.appendChild(cards);

  const lim=el('details','limits');
  lim.appendChild(el('summary',null,'Limits of this data'));
  const ul=el('ul'); (d.limits||[]).forEach(t=>ul.appendChild(el('li',null,t))); lim.appendChild(ul);
  v.appendChild(lim);

  const A=d.activity||{};
  v.appendChild(el('h3','sec','Newsstand activity · 90 days'));
  if(!(A.by_kind||[]).length){ v.appendChild(el('p','hint','No activity')); }
  else{
    v.appendChild(table(['Event','Count'], A.by_kind.map(r=>[r.kind,{n:r.n}])));
    if((A.by_day||[]).length) v.appendChild(spark(A.by_day));
    v.appendChild(el('p','hint',`Signed-in readers: ${num(A.readers)}`));
  }
  if((A.top_titles||[]).length){
    v.appendChild(el('h3','sec','Most opened'));
    v.appendChild(table(['Title','Event','Count'], A.top_titles.map(r=>[r.title,r.kind,{n:r.n}])));
  }
  if((A.revenue||[]).length){
    v.appendChild(el('h3','sec','Support taps'));
    v.appendChild(table(['Rail','Currency','Taps','Total'],
      A.revenue.map(r=>[r.via,r.currency||'',{n:r.taps},{n:(r.total||0)}])));
  }
  if((d.top_commented||[]).length){
    v.appendChild(el('h3','sec','Most discussed'));
    v.appendChild(table(['Article','Comments'], d.top_commented.map(r=>[r.title,{n:r.n}])));
  }
  if((d.top_liked||[]).length){
    v.appendChild(el('h3','sec','Most liked'));
    v.appendChild(table(['Article','Likes'], d.top_liked.map(r=>[r.title,{n:r.n}])));
  }
}
function table(head, rows){
  const t=el('table'), thead=el('thead'), tr=el('tr');
  head.forEach(h=>tr.appendChild(el('th',null,h))); thead.appendChild(tr); t.appendChild(thead);
  const tb=el('tbody');
  rows.forEach(r=>{ const row=el('tr');
    r.forEach(c=>{ if(c&&typeof c==='object'&&'n' in c){ row.appendChild(el('td','num',num(c.n))); }
                   else row.appendChild(el('td',null,c==null?'':String(c))); });
    tb.appendChild(row); });
  t.appendChild(tb); return t;
}
function spark(days){
  const wrap=el('div'); const max=Math.max(...days.map(d=>d.n),1);
  const t=el('table'), tb=el('tbody');
  days.slice(-21).forEach(d=>{ const tr=el('tr');
    tr.appendChild(el('td',null,d.day));
    tr.appendChild(el('td','num',num(d.n)));
    const td=el('td'); const b=el('span','bar'); b.style.width=Math.round(d.n/max*100)+'%';
    td.appendChild(b); tr.appendChild(td); tb.appendChild(tr); });
  t.appendChild(tb); wrap.appendChild(t); return wrap;
}

async function queuesView(){
  const v=$('#view'); v.textContent=''; v.appendChild(el('p','hint','Loading…'));
  let d; try{ d=await j('/api/queues'); }catch(e){ v.textContent='Failed: '+e.message; return; }
  v.textContent='';
  const sm=(d.tools||{}).social_manager||'#';

  const cards=el('div','cards');
  [['Comments to review',(d.comments||[]).length,sm],
   ['Letters unanswered',(d.letters||[]).length,sm],
   ['Ebooks failed',(d.ebooks||[]).filter(e=>e.status==='failed').length,null]].forEach(([k,n,url])=>{
    const c=el('div','card'+(n?' alert':'')); c.appendChild(el('b',null,num(n))); c.appendChild(el('span',null,k));
    if(url&&n){ const a=el('a',null,'Open'); a.href=url; a.target='_blank'; c.appendChild(a); }
    cards.appendChild(c);
  });
  v.appendChild(cards);

  v.appendChild(el('h3','sec','Comments to review'));
  if(!(d.comments||[]).length) v.appendChild(el('p','hint','None'));
  else v.appendChild(table(['Who','Article','Comment','When'],
    d.comments.map(c=>[c.display_name,c.article||'—',c.excerpt,fmt(c.created_at)])));

  v.appendChild(el('h3','sec','Letters unanswered'));
  if(!(d.letters||[]).length) v.appendChild(el('p','hint','None'));
  else v.appendChild(table(['Who','Subject','When'],
    d.letters.map(l=>[l.guest_name,l.subject,fmt(l.created_at)])));

  v.appendChild(el('h3','sec','Ebook requests'));
  if(!(d.ebooks||[]).length) v.appendChild(el('p','hint','None'));
  else v.appendChild(table(['Title','Requested by','Status','Note'],
    d.ebooks.map(e=>[e.title,e.requester_name||e.username||'—',e.status,e.error||''])));

  v.appendChild(el('h3','sec','Newsletter subscribers'));
  const a=el('a','btn','Download CSV'); a.href='/api/subscribers.csv';
  v.appendChild(a);
}

function draw(){ if(TAB==='run') runView(); else if(TAB==='analytics') analyticsView(); else queuesView(); }
drawLinks(); drawTabs(); draw();
</script>
</body></html>'''


if __name__ == '__main__':
    port = int(os.environ.get('NEWSROOM_PORT') or desk_kit.port_for('newsroom', CFG.get('port', 8790)))
    print(f'Newsroom -> http://localhost:{port}')
    app.run(port=port, threaded=True)
