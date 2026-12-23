#!/usr/bin/env python3
from __future__ import annotations
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

from flask import Flask, jsonify, request, render_template_string
from werkzeug.security import generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BASE))
import ve.db as _ve_db
import ve.paths as _ve_paths
from ve import desk_kit


def _load_config():
    with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as fh:
        cfg = json.load(fh)
    if cfg.get('db_path') and not os.path.isabs(cfg['db_path']):
        cfg['db_path'] = os.path.normpath(os.path.join(BASE, cfg['db_path']))
    return cfg


CFG = _load_config()
DB_PATH = _ve_paths.db_path(BASE)

app = Flask(__name__)


def get_db():
    return _ve_db.connect(DB_PATH)


def now():
    return datetime.now(timezone.utc).isoformat()


@app.route('/api/users', methods=['GET'])
def list_users():
    db = get_db()
    try:
        rows = db.execute('''SELECT u.id,u.username,u.role,u.email,u.author_id,u.last_login,u.created_at,
            a.name AS author_name FROM users u LEFT JOIN authors a ON u.author_id=a.id ORDER BY u.username''').fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        db.close()


@app.route('/api/users/authors', methods=['GET'])
def list_authors_for_link():
    db = get_db()
    try:
        rows = db.execute('SELECT id, name FROM authors ORDER BY name').fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        db.close()


@app.route('/api/users', methods=['POST'])
def create_user():
    data = request.json or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    db = get_db()
    try:
        db.execute('INSERT INTO users (username,password_hash,role,email,author_id,created_at) VALUES (?,?,?,?,?,?)',
                   [username, generate_password_hash(password), data.get('role', 'reader'),
                    data.get('email') or None, data.get('author_id') or None, now()])
        uid = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        db.commit()
        return jsonify({'id': uid, 'username': username}), 201
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/users/<int:uid>', methods=['PUT'])
def update_user(uid):
    data = request.json or {}
    db = get_db()
    try:
        ex = db.execute('SELECT * FROM users WHERE id=?', [uid]).fetchone()
        if not ex: return jsonify({'error': 'Not found'}), 404
        db.execute('UPDATE users SET role=?,email=?,author_id=? WHERE id=?', [
            data.get('role', ex['role']), data.get('email', ex['email']),
            data.get('author_id', ex['author_id']), uid])
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/users/<int:uid>/password', methods=['PUT'])
def change_password(uid):
    pw = (request.json or {}).get('password', '')
    if len(pw) < 6:
        return jsonify({'error': 'Min 6 characters'}), 400
    db = get_db()
    try:
        db.execute('UPDATE users SET password_hash=? WHERE id=?', [generate_password_hash(pw), uid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/users/<int:uid>', methods=['DELETE'])
def delete_user(uid):
    db = get_db()
    try:
        db.execute('DELETE FROM users WHERE id=?', [uid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/comments', methods=['GET'])
def list_comments():
    status = request.args.get('status', 'pending')
    db = get_db()
    try:
        if status == 'all':
            rows = db.execute('''SELECT c.*,a.title AS article_title FROM comments c
                JOIN articles a ON c.article_id=a.id ORDER BY c.created_at DESC LIMIT 400''').fetchall()
        else:
            rows = db.execute('''SELECT c.*,a.title AS article_title FROM comments c
                JOIN articles a ON c.article_id=a.id WHERE c.status=?
                ORDER BY c.created_at DESC LIMIT 400''', [status]).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        db.close()


@app.route('/api/comments/<int:cid>', methods=['PUT'])
def moderate_comment(cid):
    status = (request.json or {}).get('status', 'approved')
    db = get_db()
    try:
        db.execute('UPDATE comments SET status=? WHERE id=?', [status, cid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/comments/<int:cid>', methods=['DELETE'])
def delete_comment(cid):
    db = get_db()
    try:
        db.execute('DELETE FROM comments WHERE id=?', [cid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/letters', methods=['GET'])
def list_letters():
    status = request.args.get('status', 'all')
    db = get_db()
    try:
        q = '''SELECT l.*,u.username,
            (SELECT content FROM letter_messages WHERE letter_id=l.id ORDER BY created_at DESC LIMIT 1) AS last_msg
            FROM letters l LEFT JOIN users u ON l.user_id=u.id'''
        p = []
        if status != 'all':
            q += ' WHERE l.status=?'; p.append(status)
        q += ' ORDER BY l.last_message_at DESC'
        rows = db.execute(q, p).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        db.close()


@app.route('/api/letters/<int:lid>', methods=['GET'])
def get_letter(lid):
    db = get_db()
    try:
        letter = db.execute('SELECT l.*,u.username FROM letters l LEFT JOIN users u ON l.user_id=u.id WHERE l.id=?', [lid]).fetchone()
        if not letter: return jsonify({'error': 'Not found'}), 404
        msgs = db.execute('SELECT * FROM letter_messages WHERE letter_id=? ORDER BY created_at', [lid]).fetchall()
        d = dict(letter); d['messages'] = [dict(m) for m in msgs]
        return jsonify(d)
    finally:
        db.close()


@app.route('/api/letters/<int:lid>/reply', methods=['POST'])
def reply_letter(lid):
    body = (request.json or {}).get('content', '').strip()
    if not body:
        return jsonify({'error': 'Message required'}), 400
    db = get_db()
    try:
        if not db.execute('SELECT 1 FROM letters WHERE id=?', [lid]).fetchone():
            return jsonify({'error': 'Not found'}), 404
        ts = now()
        db.execute('INSERT INTO letter_messages (letter_id,sender,content,created_at) VALUES (?,?,?,?)',
                   [lid, 'admin', body, ts])
        db.execute("UPDATE letters SET last_message_at=?,status='replied' WHERE id=?", [ts, lid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/letters/<int:lid>/public', methods=['POST'])
def set_letter_public(lid):
    want = 1 if (request.json or {}).get('is_public') else 0
    db = get_db()
    try:
        cols = {r[1] for r in db.execute('PRAGMA table_info(letters)')}
        if 'is_public' not in cols:
            return jsonify({'error': 'letters.is_public missing -- restart '
                                     'the Desk Editor to migrate'}), 400
        if not db.execute('SELECT 1 FROM letters WHERE id=?', [lid]).fetchone():
            return jsonify({'error': 'Not found'}), 404
        db.execute('UPDATE letters SET is_public=? WHERE id=?', [want, lid])
        db.commit(); return jsonify({'success': True, 'is_public': want})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/letters/<int:lid>/close', methods=['POST'])
def close_letter(lid):
    db = get_db()
    try:
        db.execute("UPDATE letters SET status='closed' WHERE id=?", [lid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/api/notifications', methods=['GET'])
def notifications():
    db = get_db()
    try:
        pending_comments = db.execute("SELECT COUNT(*) FROM comments WHERE status='pending'").fetchone()[0]
        open_letters = db.execute("SELECT COUNT(*) FROM letters WHERE status='open'").fetchone()[0]
        return jsonify({'pending_comments': pending_comments, 'open_letters': open_letters})
    finally:
        db.close()


@app.route('/api/letters/<int:lid>/reopen', methods=['POST'])
def reopen_letter(lid):
    db = get_db()
    try:
        db.execute("UPDATE letters SET status='open' WHERE id=?", [lid])
        db.commit(); return jsonify({'success': True})
    except Exception as e:
        db.rollback(); return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/')
def index():
    return render_template_string(INDEX_HTML, kit_css=desk_kit.KIT_CSS, theme_js=desk_kit.THEME_JS,
                                  kit_js=desk_kit.toast_js(),
                                  topbar=desk_kit.topbar('social_manager', 'Social Manager',
                                                         '<nav class="kit-tabs" id="tabs"></nav>',
                                                         '<div id="notifBox"></div>'))


INDEX_HTML = r'''<!doctype html><html><head><meta charset="utf-8">
<title>Social Manager</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>{{ theme_js|safe }}</script>
<style>{{ kit_css|safe }}
#notifBox{display:flex;gap:.8rem;font-family:var(--fm);font-size:.85em}
#notifBox b{cursor:pointer;font-weight:400;text-decoration:underline}
#notifBox b.zero{color:var(--g500);text-decoration:none;cursor:default}
main{display:grid;grid-template-columns:340px 1fr;height:calc(100vh - 48px)}
.list{overflow:auto;padding:.6rem;border-right:var(--rule)}
.edit{overflow:auto;padding:1.2rem 1.6rem;max-width:56rem}
.mi{border-bottom:var(--rt);padding:.5rem .4rem;cursor:pointer}
.mi:hover{background:var(--g100)}
.mi.is-active{box-shadow:inset 0 0 0 1px var(--ink)}
.field{margin-bottom:.4rem}
textarea{min-height:80px;resize:vertical}
.wysiwyg{min-height:110px;border:1px solid var(--g300);padding:.5rem;font-family:var(--fb);font-size:1.05rem}
.wysiwyg:focus{border-color:var(--ink);outline:none}
.row{display:flex;gap:.6rem}
.row>*{flex:1}
.badge{display:inline-block;font-family:var(--fm);font-size:.8em;padding:0 .35rem;border:var(--rt);color:var(--g700)}
.msg{border:var(--rt);padding:.6rem .8rem;margin-bottom:.5rem;font-family:var(--fb);font-size:1.05rem}
.msg.admin{background:var(--g100)}
.msg .hint{font-family:var(--ui);font-size:.8rem}
.tb{display:flex;gap:.4rem;margin:.8rem 0;flex-wrap:wrap;align-items:center}
.list>.primary{width:100%;justify-content:center;margin-bottom:.6rem}
</style></head>
<body class="desk">
{{ topbar|safe }}
<main>
  <div class="list" id="list"></div>
  <div class="edit" id="edit"></div>
</main>
<script>
{{ kit_js|safe }}
const TABS = ['Users','Comments','Letters'];
let active = 'Users';
const $list = document.getElementById('list');
const $edit = document.getElementById('edit');
const $tabs = document.getElementById('tabs');
const $notifBox = document.getElementById('notifBox');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const j = (url, opts) => fetch(url, Object.assign({headers:{'Content-Type':'application/json'}}, opts))
  .then(r => r.json().then(d => { if (!r.ok) throw new Error(d.error||r.statusText); return d; }));

async function refreshNotifications(){
  try{
    const n = await j('/api/notifications');
    $notifBox.innerHTML = `<b class="${n.pending_comments?'':'zero'}" id="nComments">${n.pending_comments} pending</b>` +
      `<b class="${n.open_letters?'':'zero'}" id="nLetters">${n.open_letters} open letters</b>`;
    document.getElementById('nComments').onclick = () => { active='Comments'; renderTabs(); render(); };
    document.getElementById('nLetters').onclick = () => { active='Letters'; renderTabs(); render(); };
  } catch(e) { $notifBox.textContent = ''; }
}
refreshNotifications();
setInterval(refreshNotifications, 30000);

function renderTabs(){
  $tabs.innerHTML='';
  TABS.forEach(t=>{
    const b=document.createElement('button'); b.textContent=t; b.className = active===t?'is-on':'';
    b.onclick=()=>{active=t; renderTabs(); render();};
    $tabs.appendChild(b);
  });
}
function render(){
  $list.innerHTML=''; $edit.innerHTML='';
  if(active==='Users') return Users.init();
  if(active==='Comments') return Comments.init();
  return Mailbox.init();
}

const Users = {
  items: [], authors: [], cur: null,
  async init(){
    this.items = await j('/api/users');
    this.authors = await j('/api/users/authors');
    this.cur = null;
    this.drawList(); this.drawForm(null);
  },
  drawList(){
    $list.innerHTML='';
    const add = document.createElement('button'); add.className='primary';
    add.textContent='New user'; add.onclick=()=>{this.cur=null; this.drawForm(null);};
    $list.appendChild(add);
    this.items.forEach(u=>{
      const row=document.createElement('div'); row.className='mi'+(this.cur&&this.cur.id===u.id?' is-active':'');
      row.innerHTML = `<b>${esc(u.username)}</b> <span class="badge">${esc(u.role)}</span><br>
        <span class="hint">${esc(u.author_name||'')} ${u.last_login?('· '+esc(u.last_login).slice(0,10)):''}</span>`;
      row.onclick=()=>{this.cur=u; this.drawList(); this.drawForm(u);};
      $list.appendChild(row);
    });
  },
  drawForm(u){
    $edit.innerHTML='';
    const isNew = !u;
    const state = isNew ? {username:'',password:'',role:'reader',email:'',author_id:''} : {...u};
    const h=document.createElement('h3'); h.textContent = isNew?'New user':state.username; h.style.marginTop='0';
    $edit.appendChild(h);
    if(isNew){
      $edit.appendChild(field('Username', ()=>state.username, v=>state.username=v));
      $edit.appendChild(field('Password', ()=>state.password, v=>state.password=v, {type:'password'}));
    }
    const row = document.createElement('div'); row.className='row';
    row.append(
      field('Role', ()=>state.role, v=>state.role=v, {select:['admin','editor','author','reader']}),
      field('Email', ()=>state.email, v=>state.email=v),
    );
    $edit.appendChild(row);
    const authSel = field('Linked author', ()=>state.author_id, v=>state.author_id=v,
      {select:[['','(none)'], ...this.authors.map(a=>[String(a.id), a.name])]});
    $edit.appendChild(authSel);

    const btnRow = document.createElement('div'); btnRow.className='tb';
    const saveBtn = mini(isNew?'Create user':'Save', 'primary', async ()=>{
      saveBtn.textContent='Saving…';
      try{
        if(isNew) await j('/api/users', {method:'POST', body: JSON.stringify(state)});
        else await j(`/api/users/${u.id}`, {method:'PUT', body: JSON.stringify(state)});
        await this.init();
      }catch(e){ saveBtn.textContent=isNew?'Create user':'Save'; toast('Not saved: '+e.message); }
    });
    btnRow.appendChild(saveBtn);
    if(!isNew){
      const pw = document.createElement('input'); pw.type='password'; pw.placeholder='New password'; pw.style.maxWidth='14rem';
      const pwBtn = mini('Set password', '', async ()=>{
        if(!pw.value) { pw.focus(); return; }
        try{ await j(`/api/users/${u.id}/password`, {method:'PUT', body: JSON.stringify({password:pw.value})}); pw.value=''; toast('Password set'); }
        catch(e){ toast(e.message); }
      });
      const delBtn = twoStep(mini('Delete user', '', ()=>{}), async ()=>{
        try{ await j(`/api/users/${u.id}`, {method:'DELETE'}); toast(`Deleted ${u.username}`); await this.init(); }
        catch(e){ toast(e.message); }
      });
      btnRow.append(pw, pwBtn, delBtn);
    }
    $edit.appendChild(btnRow);
  }
};

const Comments = {
  status: 'pending', items: [],
  async init(){
    this.items = await j('/api/comments?status='+this.status);
    this.drawList();
    $edit.innerHTML = '';
  },
  drawList(){
    $list.innerHTML='';
    const filt = document.createElement('div'); filt.className='tb';
    ['pending','approved','rejected','all'].forEach(s=>{
      const b=mini(s[0].toUpperCase()+s.slice(1), this.status===s?'is-on':'ghost', async ()=>{ this.status=s; this.items=await j('/api/comments?status='+s); this.drawList(); });
      filt.appendChild(b);
    });
    $list.appendChild(filt);
    if(!this.items.length) $list.appendChild(Object.assign(document.createElement('div'),{className:'hint',textContent:'None'}));
    this.items.forEach(c=>{
      const row=document.createElement('div'); row.className='mi';
      row.innerHTML = `<b>${esc(c.display_name)}</b> <span class="badge">${esc(c.status)}</span><br>
        <span class="hint">on "${esc(c.article_title)}" · ${esc(c.created_at||'').slice(0,16)}</span>
        <div style="margin-top:.3rem">${esc(c.content).slice(0,140)}</div>`;
      row.onclick=()=>this.drawEdit(c);
      $list.appendChild(row);
    });
  },
  drawEdit(c){
    $edit.innerHTML='';
    const h=document.createElement('h3'); h.textContent=c.display_name; h.style.marginTop='0';
    const sub=document.createElement('div'); sub.className='hint'; sub.style.marginBottom='.8rem';
    sub.textContent = `on "${c.article_title}" · ${(c.created_at||'').slice(0,16)} · ${c.ip_address||''}`;
    const body=document.createElement('div'); body.className='msg'; body.style.whiteSpace='pre-wrap';
    body.textContent=c.content;
    $edit.append(h, sub, body);
    const row=document.createElement('div'); row.className='tb';
    if(c.status!=='approved') row.appendChild(mini('Approve','primary', async ()=>{ await j(`/api/comments/${c.id}`,{method:'PUT',body:JSON.stringify({status:'approved'})}); this.init(); refreshNotifications(); }));
    if(c.status!=='rejected') row.appendChild(mini('Reject','', async ()=>{ await j(`/api/comments/${c.id}`,{method:'PUT',body:JSON.stringify({status:'rejected'})}); this.init(); refreshNotifications(); }));
    row.appendChild(twoStep(mini('Delete','',()=>{}), async ()=>{ await j(`/api/comments/${c.id}`,{method:'DELETE'}); toast('Comment deleted'); this.init(); refreshNotifications(); }));
    $edit.appendChild(row);
  }
};

const Mailbox = {
  status: 'all', items: [], cur: null,
  async init(){
    this.items = await j('/api/letters?status='+this.status);
    this.cur=null;
    this.drawList();
    $edit.innerHTML = '';
  },
  drawList(){
    $list.innerHTML='';
    const filt = document.createElement('div'); filt.className='tb';
    ['all','open','replied','closed'].forEach(s=>{
      const b=mini(s[0].toUpperCase()+s.slice(1), this.status===s?'is-on':'ghost', async ()=>{ this.status=s; this.items=await j('/api/letters?status='+s); this.drawList(); });
      filt.appendChild(b);
    });
    $list.appendChild(filt);
    this.items.forEach(l=>{
      const row=document.createElement('div'); row.className='mi'+(this.cur&&this.cur.id===l.id?' is-active':'');
      row.innerHTML = `<b>${esc(l.subject)}</b> <span class="badge">${esc(l.status)}</span><br>
        <span class="hint">${esc(l.username||l.guest_name||'guest')} · ${esc(l.last_message_at||'').slice(0,16)}</span>`;
      row.onclick=async ()=>{ this.cur=l; this.drawList(); const full=await j('/api/letters/'+l.id); this.drawEdit(full); };
      $list.appendChild(row);
    });
  },
  drawEdit(l){
    $edit.innerHTML='';
    const h=document.createElement('h3'); h.textContent=l.subject; h.style.marginTop='0';
    const sub=document.createElement('div'); sub.className='hint'; sub.style.marginBottom='.8rem';
    sub.textContent = `${l.username||l.guest_name||'guest'} · ${l.status}`;
    $edit.append(h, sub);
    (l.messages||[]).forEach(m=>{
      const d=document.createElement('div'); d.className='msg'+(m.sender==='admin'?' admin':'');
      const head=document.createElement('div'); head.className='hint'; head.textContent = `${m.sender} · ${(m.created_at||'').slice(0,16)}`;
      const bodyEl=document.createElement('div');
      if(m.sender==='admin') bodyEl.innerHTML = m.content; else bodyEl.textContent = m.content;
      d.append(head, bodyEl);
      $edit.appendChild(d);
    });
    const replyWrap=document.createElement('div'); replyWrap.className='field'; replyWrap.style.marginTop='.6rem';
    replyWrap.innerHTML='<label>Reply</label>';
    const wtb=document.createElement('div'); wtb.className='tb'; wtb.style.marginBottom='.3rem';
    const canvas=document.createElement('div'); canvas.className='wysiwyg'; canvas.contentEditable='true';
    const link=linkField(canvas);
    [['Bold','bold'],['Italic','italic'],['Link','createLink']].forEach(([label,cmd])=>{
      const b=mini(label,'', ()=>{
        if(cmd==='createLink') link.open();
        else document.execCommand(cmd);
      });
      b.onmousedown=e=>e.preventDefault();
      wtb.appendChild(b);
    });
    replyWrap.append(wtb, link.row, canvas);
    $edit.appendChild(replyWrap);
    const row=document.createElement('div'); row.className='tb';
    row.appendChild(mini('Send reply','primary', async ()=>{
      if(!canvas.innerHTML.trim()) return;
      await j(`/api/letters/${l.id}/reply`, {method:'POST', body: JSON.stringify({content: canvas.innerHTML})});
      toast('Reply saved. Readers see it after the next push from Newsroom.');
      const full=await j('/api/letters/'+l.id); this.drawEdit(full); this.init(); refreshNotifications();
    }));
    if(l.status!=='closed') row.appendChild(mini('Close thread','', async ()=>{ await j(`/api/letters/${l.id}/close`,{method:'POST'}); this.init(); refreshNotifications(); }));
    else row.appendChild(mini('Reopen','', async ()=>{ await j(`/api/letters/${l.id}/reopen`,{method:'POST'}); this.init(); }));
    const pub = !!l.is_public;
    row.appendChild(mini(pub?'Remove from letters page':'Show on letters page', '', async ()=>{
      let r; try{ r = await j(`/api/letters/${l.id}/public`, {method:'POST', body: JSON.stringify({is_public: !pub})}); }
      catch(e){ toast(e.message); return; }
      if(r && r.error){ toast(r.error); return; }
      const full=await j('/api/letters/'+l.id); this.drawEdit(full);
    }));
    $edit.appendChild(row);
  }
};

function field(label, get, set, opts={}){
  const w=document.createElement('div'); w.className='field';
  const lab=document.createElement('label'); lab.textContent=label; w.appendChild(lab);
  let i;
  if(opts.select){
    i=document.createElement('select');
    i.innerHTML = opts.select.map(o=>{
      const [val,txt] = Array.isArray(o)?o:[o,o];
      return `<option value="${esc(val)}" ${String(get())===String(val)?'selected':''}>${esc(txt)}</option>`;
    }).join('');
    i.onchange=()=>set(i.value);
  } else {
    i=document.createElement('input'); if(opts.type) i.type=opts.type;
    i.value=get()??''; i.oninput=()=>set(i.value);
  }
  w.appendChild(i); return w;
}
function mini(label, cls, fn){ const b=document.createElement('button'); b.className=cls||''; b.textContent=label; b.onclick=fn; return b; }

renderTabs(); render();
</script>
</body></html>'''


if __name__ == '__main__':
    port = desk_kit.port_for('social_manager', CFG.get('port', 8788))
    print(f'Social Manager -> http://localhost:{port}')
    app.run(host='127.0.0.1', port=port, debug=False, use_reloader=False, threaded=True)
