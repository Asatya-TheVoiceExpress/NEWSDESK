// reader api: emag + newsstand -> neon
import { neon } from '@neondatabase/serverless';
import { AwsClient } from 'aws4fetch';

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

// auth: neon auth session -> reader row
const HANDLE = /^[A-Za-z0-9_.-]{2,40}$/;
const libOf = (t) => { try { return JSON.parse(t || '[]'); } catch { return []; } };

async function who(req, env, sql) {
  const ck = req.headers.get('cookie') || '';
  if (!ck.includes('session_token')) return null;
  const r = await fetch(env.NEON_AUTH_URL + '/get-session', { headers: { cookie: ck } });
  const d = r.ok ? await r.json().catch(() => null) : null;
  const u = d && d.user;
  if (!u) return null;
  let row = (await sql`SELECT username, library FROM newsstand_accounts WHERE auth_id=${u.id}`)[0];
  if (!row) {
    const want = HANDLE.test(u.name || '') ? u.name : 'reader';
    const clash = (await sql`SELECT 1 FROM newsstand_accounts WHERE lower(username)=lower(${want})`).length;
    const name = clash ? `${want}-${u.id.slice(0, 4)}` : want;
    await sql`INSERT INTO newsstand_accounts (username,library,hearts,created_at,auth_id)
      VALUES (${name}, '[]', 0, ${NOW()}, ${u.id}) ON CONFLICT DO NOTHING`;
    row = (await sql`SELECT username, library FROM newsstand_accounts WHERE auth_id=${u.id}`)[0];
  }
  return row ? { id: u.id, email: u.email, username: row.username, library: libOf(row.library) } : null;
}

// auth: /auth/* -> neon auth (first-party cookie on our domain)
async function authProxy(req, env, url) {
  const h = new Headers();
  for (const k of ['cookie', 'origin', 'content-type', 'accept', 'user-agent', 'referer', 'authorization',
    'access-control-request-method', 'access-control-request-headers']) {
    if (req.headers.get(k)) h.set(k, req.headers.get(k));
  }
  const r = await fetch(env.NEON_AUTH_URL + url.pathname.slice(5) + url.search, {
    method: req.method, headers: h, redirect: 'manual',
    body: req.method === 'GET' || req.method === 'HEAD' ? undefined : await req.arrayBuffer(),
  });
  const out = new Headers(r.headers);
  const cookies = typeof r.headers.getSetCookie === 'function' ? r.headers.getSetCookie() : [];
  if (cookies.length) {
    out.delete('set-cookie');
    for (const c of cookies) out.append('set-cookie', c.replace(/;\s*Domain=[^;]*/i, ''));
  }
  return new Response(r.body, { status: r.status, headers: out });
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

  // auth: handle-only accounts gone; sign in via /auth
  signup: async () => ({ ok: false, error: 'use_email' }),
  login: async () => ({ ok: false, error: 'use_email' }),

  me: async (sql, p, ip, me) => (me ? { ok: true, username: me.username, email: me.email, library: me.library } : { ok: false, error: 'signed_out' }),

  handle_free: async (sql, p) => {
    const u = S(p.handle, 60);
    if (!HANDLE.test(u)) return { ok: false, error: 'bad' };
    const r = await sql`SELECT 1 FROM newsstand_accounts WHERE lower(username)=lower(${u})`;
    return { ok: true, free: !r.length };
  },

  getlib: async (sql, p, ip, me) => (me ? { ok: true, library: me.library } : { ok: false, error: 'signed_out' }),

  savelib: async (sql, p, ip, me) => {
    if (!me) return { ok: false, error: 'signed_out' };
    const lib = S(p.library, 20000) || '[]';
    try { JSON.parse(lib); } catch { return { ok: false, error: 'bad library' }; }
    await sql`UPDATE newsstand_accounts SET library=${lib} WHERE auth_id=${me.id}`;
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

// files: /f/<key> -> private b2, edge cache
const FILE_KEY = /^(uploads|media|publications|web\/uploads)\/[\w.\-]+$/;
const PASS = ['content-type', 'content-length', 'content-range', 'accept-ranges', 'etag', 'last-modified'];
let b2;

async function files(req, env, ctx, url) {
  if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method', { status: 405 });
  const key = url.pathname.slice(3);
  if (!FILE_KEY.test(key) || key.includes('..')) return new Response('not found', { status: 404 });
  const ver = url.searchParams.get('v');
  const dl = url.searchParams.get('dl');
  const range = req.headers.get('range');
  const cache = caches.default;
  const ckey = new Request(url.origin + url.pathname + (ver ? '?v=' + encodeURIComponent(ver) : ''));
  let res = range ? null : await cache.match(ckey);
  if (!res) {
    b2 = b2 || new AwsClient({ accessKeyId: env.B2_KEY_ID, secretAccessKey: env.B2_APP_KEY, service: 's3', region: env.B2_REGION });
    const up = await b2.fetch(`${env.B2_ENDPOINT}/${env.B2_BUCKET}/${key}`, {
      method: req.method, headers: range ? { range } : {},
    });
    if (up.status === 404 || up.status === 403) return new Response('not found', { status: 404 });
    if (!up.ok) return new Response('upstream ' + up.status, { status: 502 });
    const h = new Headers();
    for (const k of PASS) if (up.headers.get(k)) h.set(k, up.headers.get(k));
    h.set('cache-control', ver ? 'public, max-age=31536000, immutable' : 'public, max-age=86400');
    h.set('access-control-allow-origin', '*');
    h.set('access-control-expose-headers', 'content-length, content-range, accept-ranges');
    h.set('x-content-type-options', 'nosniff');
    res = new Response(up.body, { status: up.status, headers: h });
    if (up.status === 200 && req.method === 'GET') ctx.waitUntil(cache.put(ckey, res.clone()));
  }
  if (dl) {
    res = new Response(res.body, res);
    const name = key.split('/').pop().replace(/[^\w.\-]/g, '_');
    res.headers.set('content-disposition', `attachment; filename="${name}"`);
  }
  return res;
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (url.pathname.startsWith('/f/')) return files(req, env, ctx, url);
    if (url.pathname.startsWith('/auth/')) return authProxy(req, env, url);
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
      const sql = neon(env.DATABASE_URL);
      // auth: no claimed names
      const me = await who(req, env, sql);
      p.username = me ? me.username : '';
      p.user = p.username;
      return out(await fn(sql, p, ip, me), cb);
    } catch (e) {
      console.error(action, e);
      return out({ ok: false, error: 'server error' }, cb, 500);
    }
  },
};
