// reader api: emag + newsstand -> neon
import { neon } from '@neondatabase/serverless';

const NOW = () => new Date().toISOString().slice(0, 19).replace('T', ' ');
const S = (v, n = 2000) => String(v ?? '').trim().slice(0, n);
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const CB = /^[A-Za-z_$][\w$]{0,63}$/;

function out(obj, cb, status = 200) {
  const body = cb ? `${cb}(${JSON.stringify(obj)})` : JSON.stringify(obj);
  return new Response(body, {
    status,
    headers: {
      'content-type': cb ? 'application/javascript; charset=utf-8' : 'application/json; charset=utf-8',
      'cache-control': 'no-store',
      'access-control-allow-origin': '*',
      'x-content-type-options': 'nosniff',
    },
  });
}

function target(p) {
  let kind = S(p.target_kind, 20).toLowerCase();
  let ref = S(p.target_ref, 200);
  if (!ref) { ref = S(p.article_id, 200); kind = kind || 'article'; }
  return { kind: kind === 'publication' ? 'publication' : 'article', ref };
}

const artId = (t) => (t.kind === 'article' && /^\d+$/.test(t.ref) ? Number(t.ref) : null);

async function readLib(sql, u) {
  const r = await sql`SELECT username, library FROM newsstand_accounts WHERE lower(username)=lower(${u})`;
  if (!r.length) return null;
  try { return { username: r[0].username, library: JSON.parse(r[0].library || '[]') }; }
  catch { return { username: r[0].username, library: [] }; }
}

const ACTIONS = {
  ping: async () => ({ ok: true, pong: true }),

  log: async (sql, p, ip) => {
    await sql`INSERT INTO site_activity (kind,title,file,type,amount,currency,via,username,ip_address,ref,occurred_at)
      VALUES (${S(p.kind, 40) || 'download'}, ${S(p.title, 300)}, ${S(p.file, 300)}, ${S(p.type, 40)},
              ${Number(p.amount) || 0}, ${S(p.currency, 10)}, ${S(p.via, 40)}, ${S(p.user, 80)}, ${ip},
              ${S(p.ref, 300)}, ${S(p.t, 40) || NOW()})`;
    return { ok: true };
  },

  message: async (sql, p, ip) => {
    const body = S(p.body, 5000);
    if (!body) return { ok: false, error: 'empty' };
    await sql`INSERT INTO site_messages (from_name,body,about,ip_address,created_at)
      VALUES (${S(p.from, 120) || 'anon'}, ${body}, ${S(p.ref, 300)}, ${ip}, ${NOW()})`;
    return { ok: true };
  },

  signup: async (sql, p) => {
    const u = S(p.username, 60);
    if (!u) return { ok: false, error: 'empty' };
    if (await readLib(sql, u)) return { ok: false, error: 'taken' };
    await sql`INSERT INTO newsstand_accounts (username,library,hearts,created_at) VALUES (${u}, '[]', 0, ${NOW()})`;
    return { ok: true, username: u, library: [] };
  },

  login: async (sql, p) => {
    const u = S(p.username, 60);
    if (!u) return { ok: false, error: 'empty' };
    const r = await readLib(sql, u);
    return r ? { ok: true, ...r } : { ok: false, error: 'nouser' };
  },

  getlib: async (sql, p) => {
    const r = await readLib(sql, S(p.username, 60));
    return r ? { ok: true, library: r.library } : { ok: false, error: 'nouser' };
  },

  savelib: async (sql, p) => {
    const u = S(p.username, 60);
    if (!u) return { ok: false, error: 'empty' };
    let lib = S(p.library, 20000) || '[]';
    try { JSON.parse(lib); } catch { return { ok: false, error: 'bad library' }; }
    await sql`INSERT INTO newsstand_accounts (username,library,hearts,created_at) VALUES (${u}, ${lib}, 0, ${NOW()})
      ON CONFLICT (username) DO UPDATE SET library=excluded.library`;
    return { ok: true };
  },

  comments_get: async (sql, p) => {
    const t = target(p);
    if (!t.ref) return [];
    const r = await sql`SELECT id, created_at, article_id, display_name, content, username, target_kind, target_ref, selected_text
      FROM comments WHERE target_kind=${t.kind} AND target_ref=${t.ref} AND status='approved' ORDER BY created_at`;
    return r.map((c) => ({ ...c, username: c.username || '', selected_text: c.selected_text || '' }));
  },

  comments_add: async (sql, p, ip) => {
    const name = S(p.display_name, 80);
    const content = S(p.content, 4000);
    if (!name || !content) return { ok: false, error: 'Name and comment required' };
    const t = target(p);
    if (!t.ref) return { ok: false, error: 'Nothing to comment on' };
    await sql`INSERT INTO comments (target_kind,target_ref,article_id,display_name,content,ip_address,status,created_at,username,selected_text)
      VALUES (${t.kind}, ${t.ref}, ${artId(t)}, ${name}, ${content}, ${ip}, 'pending', ${NOW()}, ${S(p.username, 60)}, ${S(p.selected_text, 500)})`;
    return { ok: true, moderated: true };
  },

  like_add: async (sql, p) => {
    const t = target(p);
    if (!t.ref) return { ok: false, error: 'empty' };
    const r = await sql`INSERT INTO article_likes (target_kind,target_ref,article_id,count,updated_at)
      VALUES (${t.kind}, ${t.ref}, ${artId(t)}, 1, ${NOW()})
      ON CONFLICT (target_kind,target_ref) DO UPDATE SET count=article_likes.count+1, updated_at=excluded.updated_at
      RETURNING count`;
    return { ok: true, count: Number(r[0].count) };
  },

  like_count: async (sql, p) => {
    const t = target(p);
    const r = await sql`SELECT count FROM article_likes WHERE target_kind=${t.kind} AND target_ref=${t.ref}`;
    return { ok: true, count: r.length ? Number(r[0].count) : 0 };
  },

  likes_all: async (sql) => {
    const r = await sql`SELECT target_ref, count FROM article_likes WHERE target_kind='article'`;
    return { ok: true, counts: Object.fromEntries(r.map((x) => [x.target_ref, Number(x.count) || 0])) };
  },

  letters_add: async (sql, p, ip) => {
    const name = S(p.name, 120) || 'Anonymous';
    const subject = S(p.subject, 300);
    const content = S(p.content, 10000);
    if (!subject || !content) return { ok: false, error: 'Subject and message required' };
    const now = NOW();
    const r = await sql`INSERT INTO letters (guest_name,subject,status,created_at,last_message_at,source,username,is_public,ip_address)
      VALUES (${name}, ${subject}, 'open', ${now}, ${now}, 'web', ${S(p.username, 60) || null}, 1, ${ip}) RETURNING id`;
    await sql`INSERT INTO letter_messages (letter_id,sender,content,created_at) VALUES (${r[0].id}, 'guest', ${content}, ${now})`;
    return { ok: true };
  },

  subscribe: async (sql, p, ip) => {
    const email = S(p.email, 254).toLowerCase();
    if (!EMAIL.test(email)) return { ok: false, error: 'Enter a valid email' };
    const r = await sql`INSERT INTO newsletter_subscribers (email,ip_address,subscribed_at) VALUES (${email}, ${ip}, ${NOW()})
      ON CONFLICT (email) DO NOTHING RETURNING id`;
    return r.length ? { ok: true } : { ok: true, already: true };
  },

  annotation_add: async (sql, p) => {
    const note = S(p.note, 2000);
    const t = target(p);
    if (!t.ref || !note) return { ok: false, error: 'missing fields' };
    await sql`INSERT INTO sheet_annotations (article_id,selected_text,note,created_at,target_kind,target_ref,username)
      VALUES (${artId(t)}, ${S(p.selected_text, 500)}, ${note}, ${NOW()}, ${t.kind}, ${t.ref}, ${S(p.username, 60)})`;
    return { ok: true };
  },

  ebook_request_add: async (sql, p) => {
    const title = S(p.title, 200);
    const ids = S(p.article_ids, 2000);
    if (!title || !/^\d+(,\d+)*$/.test(ids.replace(/\s/g, ''))) return { ok: false, error: 'Title and at least one article required' };
    const email = S(p.email, 254);
    await sql`INSERT INTO ebook_requests (username,requester_name,title,article_ids,status,created_at,email,creator,description)
      VALUES (${S(p.username, 60)}, ${S(p.name, 120) || 'Anonymous'}, ${title}, ${ids.replace(/\s/g, '')}, 'pending', ${NOW()},
              ${EMAIL.test(email) ? email : null}, ${S(p.creator, 200)}, ${S(p.description, 1000)})`;
    return { ok: true };
  },
};

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    let p = Object.fromEntries(url.searchParams);
    if (req.method === 'OPTIONS') return out({ ok: true });
    if (req.method === 'POST') {
      try { p = { ...p, ...(await req.json()) }; } catch { /* form-less */ }
    }
    const cb = CB.test(p.callback || '') ? p.callback : null;
    const action = S(p.action, 40).toLowerCase();
    const fn = ACTIONS[action];
    if (!fn) return out({ ok: false, error: 'unknown action: ' + action }, cb, 404);
    const ip = req.headers.get('cf-connecting-ip') || '';
    try {
      return out(await fn(neon(env.DATABASE_URL), p, ip), cb);
    } catch (e) {
      console.error(action, e);
      return out({ ok: false, error: 'server error' }, cb, 500);
    }
  },
};
