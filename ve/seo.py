"""static pages, link previews, sitemap, rss for the emag."""
import html
import json
import os
import re
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from ve.paths import ROOT

SITE = 'The Voice Express'
TAGLINE = 'Truth Takes Time'
ABOUT = f'{SITE}. Independent journalism. {TAGLINE}.'
IST = timezone(timedelta(hours=5, minutes=30))
WRITERS = ('author', 'co-author')
ROLE = {'photographer': 'Photos by', 'illustrator': 'Art by', 'translator': 'Translation by',
        'editor': 'Edited by', 'as-told-to': 'As told to', 'reporting': 'Additional reporting by',
        'typesetter': 'Typeset by', 'post-editor': 'Post-edited by'}
UPLOADS = os.path.join(ROOT, 'static', 'uploads')
FONTS = os.path.join(ROOT, 'static', 'fonts', 'vendor')
CARD_V = '1'

PAGES = [  # path, title, blurb
    ('columns', 'Columns', ''), ('photo-stories', 'Photo stories', ''),
    ('poetry', 'Poetry', ''), ('press-releases', 'Press releases', ''),
    ('timeline', 'Timeline', ''), ('map', 'Map', ''), ('newsstand', 'Newsstand', ''),
    ('newsletter', 'Newsletter', ''), ('authors', 'Contributors', ''), ('about', 'About', ''),
    ('submissions', 'Submission Guidelines', ''), ('letters', 'Letters', ''), ('puzzles', 'Puzzles', ''),
]
PROFILE = re.compile(r'/(guest-)?authors?/|muckrack\.com/|linkedin\.com/|orcid\.org/|//(www\.)?(x|twitter|instagram|github)\.com/', re.I)
HIDDEN = [('search', 'Search'), ('ebook', 'Create Ebook')]

esc = lambda v: html.escape(str(v or ''), quote=True)
enc = lambda v: urllib.parse.quote(str(v), safe="!'()*")


def slug_of(name):
    s = unicodedata.normalize('NFKD', str(name or '')).lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def text_of(h):
    h = re.sub(r'<(script|style)\b.*?</\1>', ' ', h or '', flags=re.S | re.I)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h))).strip()


def clip(t, n):
    t = re.sub(r'\s+', ' ', t or '').strip()
    return t if len(t) <= n else t[:n - 1].rsplit(' ', 1)[0].rstrip(' ,;:-') + '…'


def when(v, naive=IST):
    v = str(v or '').strip().replace(' ', 'T').replace('Z', '+00:00')
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=naive)).astimezone(IST)


class Site:
    def __init__(self, out, track, cname):
        self.out, self.track = out, track
        self.base = 'https://' + (cname or 'emag.thevoiceexpress.in')
        self.shell = open(os.path.join(out, 'index.html'), encoding='utf-8').read()
        self.urls = []
        self.n = 0
        self.arts = [self.read(f'articles/{a["id"]}.json') or a for a in self.read('articles.json') or []]
        self.arts.sort(key=lambda a: str(a.get('published_at')), reverse=True)
        self.authors = self.read('authors.json') or []
        self.cards = {}

    def read(self, name):
        try:
            with open(os.path.join(self.out, 'data', name), encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def abs(self, u):
        return urllib.parse.urljoin(self.base + '/', u or '')

    def write(self, rel, body):
        p = self.track(os.path.join(self.out, *rel.split('/')))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            with open(p, encoding='utf-8') as fh:
                if fh.read() == body:
                    return
        except OSError:
            pass
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(body)

    # one page
    def page(self, path, title, desc, body, *, image=None, alt='', kind='website', head='', ld=None,
             lang='en', index=True, mod=None, pics=(), news=None, file=None):
        url = self.base + path
        full = f'{title} — {SITE}' if title else f'{SITE} — {TAGLINE}'
        desc = clip(desc or ABOUT, 300)
        image = self.abs(image or self.card('default', None, ''))
        m = [f'<title>{esc(full)}</title>', f'<meta name="description" content="{esc(desc)}">']
        if index:
            m += [f'<link rel="canonical" href="{esc(url)}">',
                  '<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">']
        else:
            m.append('<meta name="robots" content="noindex,follow">')
        og = [('og:site_name', SITE), ('og:type', kind), ('og:title', title or SITE), ('og:description', desc),
              ('og:url', url), ('og:image', image), ('og:image:width', 1200), ('og:image:height', 630),
              ('og:image:alt', alt or title or SITE), ('og:locale', 'hi_IN' if lang == 'hi' else 'en_GB')]
        m += [f'<meta property="{k}" content="{esc(v)}">' for k, v in og]
        m += [f'<meta name="{k}" content="{esc(v)}">' for k, v in (
            ('twitter:card', 'summary_large_image'), ('twitter:title', title or SITE),
            ('twitter:description', desc), ('twitter:image', image))]
        m.append(f'<link rel="alternate" type="application/rss+xml" title="{SITE}" href="{self.base}/feed.xml">')
        m.append(head)
        for x in ([ld] if isinstance(ld, dict) else ld or []):
            m.append('<script type="application/ld+json">'
                     + json.dumps(x, ensure_ascii=False).replace('<', '\\u003c') + '</script>')
        s = re.sub(r'<title>.*?</title>\n?', '', self.shell, flags=re.S)
        s = re.sub(r'<meta name="description"[^>]*>\n?', '', s)
        s = s.replace('<html lang="en">', f'<html lang="{esc(lang)}">', 1)
        s = s.replace('</head>', '\n'.join(x for x in m if x) + '\n</head>', 1)
        s = s.replace('<div id="root"></div>', f'<div id="root">{self.top()}<main>{body}</main></div>', 1)
        self.write(file or (path.strip('/') + '/index.html' if path != '/' else 'index.html'), s)
        self.n += 1
        if index:
            self.urls.append((url, mod, [self.abs(p) for p in pics], news))

    def top(self):
        nav = [('/', 'Home')] + [(f'/{s["slug"]}/', s['name']) for s in self.sections if s['slug'] != 'poetry'] \
            + [(f'/{p}/', t) for p, t, _ in PAGES]
        links = ''.join(f'<a class="lnk nav-item" href="{esc(h)}">{esc(t)}</a>' for h, t in nav)
        return (f'<header id="masthead"><div class="mh-top"><div class="mh-brand"><h1><a class="lnk" href="/">{SITE}</a></h1>'
                f'<div class="mh-tagline">The Truth Takes Time</div></div></div>'
                f'<nav class="nav-bar">{links}</nav></header>')

    # share image, 1200x630
    def card(self, key, src, title):
        rel = f'static/og/{key}.jpg'
        if key in self.cards:
            return self.cards[key]
        p = self.track(os.path.join(self.out, *rel.split('/')))
        local = self.local(src)
        stamp = f'{CARD_V}|{title if not local else os.path.basename(local) + str(os.path.getsize(local))}'
        note = self.track(os.path.join(self.out, 'data', 'og.json'))
        if not hasattr(self, 'og'):
            self.og = self.read('og.json') or {}
        if self.og.get(key) != stamp or not os.path.exists(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            try:
                img = photo_card(local) if local else None
            except Exception as e:
                print(f'[seo] {key}: {e}')
                img = None
            (img or title_card(title)).save(p, 'JPEG', quality=80, optimize=True, progressive=True)
            self.og[key] = stamp
            with open(note, 'w', encoding='utf-8') as fh:
                json.dump(self.og, fh, ensure_ascii=False)
        v = abs(hash_of(stamp)) % 10 ** 6
        self.cards[key] = f'/{rel}?v={v}'
        return self.cards[key]

    def local(self, src):
        fn = os.path.basename(urllib.parse.urlparse(src or '').path)
        if not fn or '/uploads/' not in (src or ''):
            return None
        stem = os.path.splitext(fn)[0]
        for f in [fn] + [stem + x for x in ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.JPG', '.PNG')]:
            p = os.path.join(UPLOADS, f)
            if os.path.exists(p):
                return p
        return None

    # bits
    def person(self, a):
        return {'@type': 'Person', 'name': a['name'], 'url': self.abs(author_path(a))}

    def org(self):
        return {'@type': 'NewsMediaOrganization', '@id': self.base + '/#org', 'name': SITE, 'url': self.base + '/',
                'logo': {'@type': 'ImageObject', 'url': self.base + '/static/tve_logo.png'}}

    def listing(self, arts):
        out = []
        for a in arts:
            d = when(a.get('published_at'))
            out.append(f'<li class="sr-item"><div><a href="{esc(art_path(a))}"><b>{esc(a["title"].strip())}</b></a>'
                       f'<div>{esc(clip(a.get("excerpt") or text_of(a.get("content")), 220))}</div>'
                       f'<small>{esc(a.get("author_name"))}{" · " + d.strftime("%-d %B %Y") if d else ""}</small></div></li>')
        return '<ul style="list-style:none;padding:0">' + ''.join(out) + '</ul>'

    def crumbs(self, *items):
        return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': n, 'item': self.abs(p)} for i, (n, p) in enumerate(items, 1)]}


def hash_of(s):
    h = 2166136261
    for b in s.encode():
        h = ((h ^ b) * 16777619) & 0xffffffff
    return h


def art_path(a):
    return f'/article/{enc(a.get("slug") or a["id"])}/'


def author_path(a):
    return f'/author/{enc(slug_of(a["name"]) or a["id"])}/'


def photo_card(path):
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA')
            bg = Image.new('RGBA', im.size, '#fafaf8')
            im = Image.alpha_composite(bg, im)
        return ImageOps.fit(im.convert('RGB'), (1200, 630), Image.LANCZOS, centering=(.5, .35))


def title_card(title):
    from PIL import Image, ImageDraw, ImageFont

    def font(name, size, wght=None):
        f = ImageFont.truetype(os.path.join(FONTS, name), size)
        if wght:
            axes = f.get_variation_axes()
            f.set_variation_by_axes([wght if (a.get('maximum') or 0) >= 700 and a.get('minimum', 0) >= 100 else a['default']
                                     for a in axes])
        return f
    im = Image.new('RGB', (1200, 630), '#fafaf8')
    d = ImageDraw.Draw(im)
    ink = '#0a0a0a'
    d.rectangle((40, 40, 1160, 590), outline=ink, width=3)
    if not title:
        d.text((600, 290), SITE, font=font('PlayfairDisplay-wght.woff2', 110, 900), fill=ink, anchor='mm')
        d.text((600, 400), TAGLINE.upper(), font=font('CourierPrime-Regular.woff2', 30), fill='#555553', anchor='mm')
        return im
    face = 'NotoSerifDevanagari-wdth-wght.woff2' if re.search(r'[\u0900-\u097f]', title) else 'PlayfairDisplay-wght.woff2'
    for size in (110, 92, 78, 66, 56, 48, 42):
        f = font(face, size, 700)
        lines, cur = [], ''
        for w in title.split():
            t = (cur + ' ' + w).strip()
            if cur and d.textlength(t, font=f) > 1010:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        lh = size * 1.3
        if len(lines) * lh <= 400 and all(d.textlength(x, font=f) <= 1010 for x in lines):
            break
    y = 90 + (400 - len(lines) * lh) / 2 + lh / 2
    for x in lines:
        d.text((95, y), x, font=f, fill=ink, anchor='lm')
        y += lh
    d.line((95, 515, 1105, 515), fill=ink, width=2)
    d.text((95, 552), SITE, font=font('PlayfairDisplay-wght.woff2', 34, 900), fill=ink, anchor='lm')
    return im


def article(s, a):
    title = a['title'].strip()
    path = art_path(a)
    cred = a.get('authors') or []
    writers = [c for c in cred if (c.get('role') or 'author') in WRITERS]
    body = re.sub(r'<(script|style|iframe)\b.*?</\1>', '', a.get('content') or '', flags=re.S | re.I)
    plain = text_of(body)
    desc = a.get('excerpt') or a.get('seo_description') or a.get('subtitle') or plain
    pub, mod = when(a.get('published_at')), when(a.get('updated_at'), timezone.utc)
    if pub and mod and mod < pub:
        mod = pub
    lang = a.get('language') or 'en'
    if lang == 'en' and len(re.findall(r'[\u0900-\u097f]', plain)) > len(plain) * .4:
        lang = 'hi'
    pics = [x for x in [a.get('featured_image')] + re.findall(r'<img[^>]+src="([^"]+)"', body) if x]
    pics = list(dict.fromkeys(pics))
    card = s.card(str(a['id']), pics[0] if pics else None, title)
    tags = [t['name'] for t in a.get('tags') or []]
    sect = a.get('section_name') or a.get('category_name')

    head = [f'<meta name="author" content="{esc(", ".join(w["name"] for w in writers) or SITE)}">']
    if pub:
        head.append(f'<meta property="article:published_time" content="{pub.isoformat(timespec="seconds")}">')
    if mod:
        head.append(f'<meta property="article:modified_time" content="{mod.isoformat(timespec="seconds")}">')
    head += [f'<meta property="article:author" content="{esc(s.abs(author_path(w)))}">' for w in writers]
    if sect:
        head.append(f'<meta property="article:section" content="{esc(sect)}">')
    head += [f'<meta property="article:tag" content="{esc(t)}">' for t in tags]

    ld = {'@context': 'https://schema.org', '@type': 'Article' if a.get('section_slug') == 'poetry' else 'NewsArticle',
          'mainEntityOfPage': {'@type': 'WebPage', '@id': s.base + path}, 'url': s.base + path,
          'headline': title, 'description': clip(desc, 300), 'image': [s.abs(card)] + [s.abs(p) for p in pics[:1]],
          'author': [s.person(w) for w in writers] or s.org(), 'publisher': s.org(), 'inLanguage': lang,
          'isAccessibleForFree': True, 'wordCount': len(plain.split())}
    if pub:
        ld['datePublished'] = pub.isoformat(timespec='seconds')
    if mod:
        ld['dateModified'] = mod.isoformat(timespec='seconds')
    if sect:
        ld['articleSection'] = sect
    if tags:
        ld['keywords'] = tags
    eds = [s.person(c) for c in cred if c.get('role') == 'editor']
    if eds:
        ld['editor'] = eds
    if a.get('location_name'):
        ld['contentLocation'] = {'@type': 'Place', 'name': a['location_name']}

    who = lambda c: f'<a class="lnk" rel="author" href="{esc(author_path(c))}">{esc(c["name"])}</a>'
    by = ('By ' + ', '.join(who(w) for w in writers)) if writers else ''
    rest = [f'{ROLE.get(c["role"], c["role"].title() + " by")} {who(c)}' for c in cred if c not in writers]
    line = ' — '.join(x for x in [by] + rest + [esc(a.get('location_name'))] if x)
    sub, exc = (a.get('subtitle') or '').strip(), (a.get('excerpt') or '').strip()
    verse = a.get('section_slug') == 'poetry'
    out = ['<article class="art-wrap">']
    if a.get('category_slug'):
        out.append(f'<div class="art-cat-lbl"><a class="lnk" href="/{esc(a["category_slug"])}/">{esc(a["category_name"])}</a></div>')
    out.append(f'<h1 class="art-title">{esc(title)}</h1>')
    if sub:
        out.append(f'<div class="art-subtitle">{esc(sub)}</div>')
    if exc and exc != sub:
        out.append(f'<div class="art-deck">{esc(exc)}</div>')
    out.append(f'<div class="art-byline">{line}</div>')
    if pub:
        out.append(f'<div class="art-metabar"><time datetime="{pub.isoformat(timespec="seconds")}">{pub.strftime("%-d %B %Y")}</time></div>')
    if a.get('featured_image'):
        out.append(f'<div class="art-fimg"><img src="{esc(a["featured_image"])}" alt="{esc(title)}"></div>')
    out.append(f'<div class="art-content{" is-poetry" if verse else ""}">{body}</div>')
    bios = ''.join(f'<p><b>{who(c)}</b> {esc(c.get("bio"))}</p>' for c in {c["id"]: c for c in cred}.values() if c.get('bio'))
    out.append(bios)
    if tags:
        out.append('<div class="tags">' + ''.join(f'<a class="lnk tag" href="/search/?q={enc(t)}">{esc(t)}</a>' for t in tags) + '</div>')
    if a.get('related'):
        out.append('<h3>Related Stories</h3><ul>' + ''.join(
            f'<li><a href="{esc(art_path(r))}">{esc(r["title"].strip())}</a></li>' for r in a['related']) + '</ul>')
    out.append('</article>')

    trail = [('Home', '/')] + ([(a['category_name'], f'/{a["category_slug"]}/')] if a.get('category_slug') else []) + [(title, path)]
    recent = pub and datetime.now(IST) - pub < timedelta(days=2)
    s.page(path, title, desc, ''.join(out), image=card, alt=title, kind='article', head='\n'.join(head),
           ld=[ld, s.crumbs(*trail)], lang=lang, mod=mod or pub, pics=pics[:10], news=(title, pub, lang) if recent else None)


def feed(s, path, title, link, arts):
    x = lambda v: esc(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(v or '')))
    items = []
    for a in arts[:50]:
        u, d = s.base + art_path(a), when(a.get('published_at'))
        wr = [c['name'] for c in a.get('authors') or [] if (c.get('role') or 'author') in WRITERS]
        items.append(f'<item><title>{x(a["title"].strip())}</title><link>{x(u)}</link><guid isPermaLink="true">{x(u)}</guid>'
                     + (f'<pubDate>{format_datetime(d)}</pubDate>' if d else '')
                     + ''.join(f'<dc:creator>{x(w)}</dc:creator>' for w in wr or [SITE])
                     + ''.join(f'<category>{x(c)}</category>' for c in (a.get('section_name'), a.get('category_name')) if c)
                     + f'<description>{x(clip(a.get("excerpt") or text_of(a.get("content")), 500))}</description>'
                     + f'<media:content url="{x(s.abs(s.card(str(a["id"]), None, "")))}" medium="image"/></item>')
    s.write(path, '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
            f'<title>{x(title)}</title><link>{x(s.base + link)}</link><description>{x(ABOUT)}</description><language>en</language>'
            f'<atom:link href="{x(s.base)}/{x(path)}" rel="self" type="application/rss+xml"/>' + '\n'.join(items) + '</channel></rss>\n')


def build(out, track, cname=None):
    s = Site(out, track, cname)
    arts = s.arts
    s.sections = [x for x in s.read('sections.json') or [] if x.get('article_count')]
    cats = [x for x in s.read('categories.json') or [] if x.get('article_count')]
    head = lambda t, extra='': f'<div class="page"><div class="page-head"><h1 class="page-title">{esc(t)}</h1>{extra}</div>'
    done = set()

    for a in arts:
        article(s, a)

    # writers
    cols = s.read('columns.json') or []
    seen = {}
    for au in s.authors:
        p = author_path(au)
        if p in seen:
            print(f'[seo] two authors share {p}: {seen[p]}, {au["name"]}')
        seen[p] = au['name']
        mine = lambda roles: [a for a in arts if any(c['id'] == au['id'] and ((c.get('role') or 'author') in WRITERS) == roles
                                                     for c in a.get('authors') or [])]
        wrote, helped = mine(True), [a for a in mine(False)]
        helped = [a for a in helped if a not in wrote]
        links = [l['url'] for l in au.get('links') or []]
        same = [u for u in links if PROFILE.search(u)]
        mycols = [c for c in cols if any(x.get('id') == au['id'] for x in c.get('authors') or [])]
        if au.get('social_twitter'):
            same.append('https://x.com/' + au['social_twitter'].lstrip('@'))
        if au.get('social_instagram'):
            same.append('https://instagram.com/' + au['social_instagram'].lstrip('@'))
        ld = {'@type': 'Person', '@id': s.base + p, 'name': au['name'], 'url': s.base + p, 'worksFor': s.org()}
        if au.get('bio'):
            ld['description'] = au['bio']
        if au.get('role'):
            ld['jobTitle'] = au['role']
        if same:
            ld['sameAs'] = same
        img = au.get('avatar_url')
        if img:
            ld['image'] = s.abs(img)
        body = head(au['name'], f'<div class="page-sub">{esc(au.get("role"))}</div>') + f'<p>{esc(au.get("bio"))}</p>'
        body += ''.join(f'<p><a rel="me" href="{esc(u)}">{esc(u)}</a></p>' for u in dict.fromkeys(links + same))
        if mycols:
            body += '<h2>Columns</h2><ul>' + ''.join(f'<li><a href="/column/{enc(c["slug"])}/">{esc(c["title"])}</a></li>' for c in mycols) + '</ul>'
        body += (f'<h2>Stories</h2>{s.listing(wrote)}' if wrote else '') + (f'<h2>Contributed to</h2>{s.listing(helped)}' if helped else '')
        fp = p.strip('/') + '/feed.xml'
        extra = f'<link rel="alternate" type="application/rss+xml" title="{esc(au["name"])}" href="{esc(s.base)}/{esc(fp)}">' if wrote else ''
        s.page(p, au['name'], au.get('bio') or f'{au["name"]} at {SITE}.', body + '</div>', kind='profile', head=extra,
               image=s.card('author-' + (slug_of(au['name']) or str(au['id'])), img, au['name']),
               ld={'@context': 'https://schema.org', '@type': 'ProfilePage', 'mainEntity': ld},
               index=bool(wrote or helped or mycols))
        if wrote:
            feed(s, urllib.parse.unquote(fp), f'{au["name"]} — {SITE}', p, wrote)

    # columns
    clist = ''
    for c in cols:
        cp = f'/column/{enc(c["slug"])}/'
        clist += f'<li><a href="{esc(cp)}">{esc(c["title"])}</a> {esc(c.get("subtitle"))}</li>'
        ents = c.get('entries') or []
        for e in ents:
            ep = f'{cp}{e["id"]}/'
            d = when(e.get('entry_date'))
            pan = e.get('panels') or []
            pan = pan if isinstance(pan, list) else []
            pics = [x for x in [e.get('cover_image')] + [q.get('image') for q in pan] if x]
            figs = ''.join('<figure>' + (f'<img src="{esc(q["image"])}" alt="{esc(q.get("caption") or e["title"])}">' if q.get('image') else '')
                           + (f'<figcaption>{q["caption"]}</figcaption>' if q.get('caption') else '')
                           + (f'<div>{q["text"]}</div>' if q.get('text') else '') + '</figure>' for q in pan)
            cover = f'<div class="art-fimg"><img src="{esc(e["cover_image"])}" alt="{esc(e["title"])}"></div>' if e.get('cover_image') else ''
            desc = e.get('subtitle') or text_of(e.get('body')) or f'{c["title"]}, {SITE}'
            by = c.get('byline_auto') or ''
            auth = [s.person(x) for x in c.get('authors') or [] if (x.get('role') or 'author') in WRITERS]
            ld = {'@context': 'https://schema.org', '@type': 'Article', 'url': s.base + ep, 'headline': e['title'],
                  'description': clip(desc, 300), 'author': auth or s.org(), 'publisher': s.org(),
                  'isPartOf': {'@type': 'CreativeWorkSeries', 'name': c['title'], 'url': s.base + cp}}
            card = s.card(f'col-{e["id"]}', pics[0] if pics else None, e['title'])
            ld['image'] = [s.abs(card)]
            h = f'<meta name="author" content="{esc(by or SITE)}">'
            if d:
                ld['datePublished'] = d.isoformat(timespec='seconds')
                h += f'\n<meta property="article:published_time" content="{d.isoformat(timespec="seconds")}">'
            s.page(ep, f'{e["title"]} — {c["title"]}', desc,
                   f'<article class="art-wrap"><div class="art-cat-lbl"><a class="lnk" href="{esc(cp)}">{esc(c["title"])}</a></div>'
                   f'<h1 class="art-title">{esc(e["title"])}</h1><div class="art-deck">{esc(e.get("subtitle"))}</div>'
                   f'<div class="art-byline">{esc(by)}{" · " + d.strftime("%-d %B %Y") if d else ""}</div>{cover}'
                   f'<div class="art-content">{e.get("body") or ""}{figs}</div></article>',
                   image=card, kind='article', head=h, ld=ld, mod=when(e.get('updated_at'), timezone.utc) or d, pics=pics[:10])
        s.page(cp, c['title'], c.get('description') or c.get('subtitle'),
               head(c['title'], f'<div class="page-sub">{esc(c.get("subtitle"))}</div>') + f'<p>{esc(c.get("description"))}</p><ul>'
               + ''.join(f'<li><a href="{esc(cp)}{e["id"]}/">{esc(e["title"])}</a> {esc(str(e.get("entry_date") or "")[:10])}</li>' for e in ents)
               + '</ul></div>', image=s.card(f'column-{c["slug"]}', c.get('cover_image'), c['title']))

    # newsletters
    nl = s.read('newsletters.json') or {}
    nls = ''
    now = {a['id']: a['slug'] for a in arts if a.get('slug')}
    for n in (nl.get('issues') if isinstance(nl, dict) else None) or []:
        if not n or not n.get('year'):
            continue
        ym = f'{n["year"]}-{int(n["month"]):02d}'
        c = n.get('content') or {}
        c = json.loads(c or '{}') if isinstance(c, str) else c
        nls += f'<li><a href="/newsletter/{ym}/">{esc(n.get("title"))}</a></li>'
        s.page(f'/newsletter/{ym}/', n.get('title'), c.get('editorial'),
               head(n.get('title'), f'<div class="page-sub">{esc(c.get("editorial"))}</div>') + s.listing([{**x, 'slug': now.get(x.get('id'), x.get('slug'))} for x in c.get('articles') or []]) + '</div>')

    # lists
    pages = s.read('pages.json') or {}
    pick = {'photo-stories': lambda a: a.get('category_slug') == 'photo-essays',
            'poetry': lambda a: a.get('section_slug') == 'poetry',
            'press-releases': lambda a: a.get('category_slug') == 'press-releases',
            'letters': lambda a: a.get('category_slug') == 'letters',
            'timeline': lambda a: True, 'map': lambda a: a.get('latitude')}
    for p, t, _ in PAGES:
        done.add(p)
        body, desc = head(t), f'{t} — {ABOUT}'
        if p in pick:
            body += s.listing([a for a in arts if pick[p](a)])
        elif p == 'authors':
            body += '<ul>' + ''.join(f'<li><a href="{esc(author_path(x))}">{esc(x["name"])}</a> {esc(clip(x.get("bio"), 160))}</li>' for x in s.authors) + '</ul>'
        elif p == 'columns':
            body += f'<ul>{clist}</ul>'
        elif p == 'newsletter':
            body += f'<ul>{nls}</ul>'
        elif p == 'newsstand':
            body += '<ul>' + ''.join(f'<li><a href="{esc(x["download_url"])}">{esc(x.get("title"))}</a></li>'
                                     for x in s.read('publications.json') or [] if x.get('download_url')) + '</ul>'
        elif p in pages:
            h = pages[p].get('content') or pages[p].get('body') or ''
            body, desc = f'<div class="page"><div class="art-content">{h}</div>', clip(text_of(h), 300) or desc
        s.page(f'/{p}/', t, desc, body + '</div>')
    for kind, rows in (('section_slug', s.sections), ('category_slug', cats)):
        for x in rows:
            if x['slug'] in done:
                continue
            done.add(x['slug'])
            mine = [a for a in arts if a.get(kind) == x['slug']]
            if x['slug'] == 'photo-essays':
                s.page('/photo-essays/', x['name'], '', head(x['name']) + s.listing(mine) + '</div>', index=False)
                continue
            s.page(f'/{x["slug"]}/', x['name'], x.get('description') or f'{x["name"]} — {ABOUT}', head(x['name']) + s.listing(mine) + '</div>',
                   ld=s.crumbs(('Home', '/'), (x['name'], f'/{x["slug"]}/')))
    for p, t in HIDDEN:
        s.page(f'/{p}/', t, '', head(t) + '</div>', index=False)

    s.page('/404', 'Page not found', '', head('Page not found') + '<p><a href="/">Home</a></p></div>', index=False, file='404.html')
    s.page('/', '', ABOUT, '<div class="page">' + s.listing(arts) + '</div>', mod=max((m for _, m, _, _ in s.urls if m), default=None),
           ld=[{'@context': 'https://schema.org', **s.org()},
               {'@context': 'https://schema.org', '@type': 'WebSite', 'name': SITE, 'url': s.base + '/', 'publisher': {'@id': s.base + '/#org'}}])

    feed(s, 'feed.xml', SITE, '/', arts)
    rows = []
    for u, mod, pics, news in s.urls:
        r = f'<url><loc>{esc(u)}</loc>' + (f'<lastmod>{mod.isoformat(timespec="seconds")}</lastmod>' if mod else '')
        if news:
            r += (f'<news:news><news:publication><news:name>{SITE}</news:name><news:language>{news[2]}</news:language></news:publication>'
                  f'<news:publication_date>{news[1].isoformat(timespec="seconds")}</news:publication_date><news:title>{esc(news[0])}</news:title></news:news>')
        rows.append(r + ''.join(f'<image:image><image:loc>{esc(p)}</image:loc></image:image>' for p in pics) + '</url>')
    s.write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + '\n'.join(rows) + '\n</urlset>\n')
    s.write('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {s.base}/sitemap.xml\n')
    return f'{s.n} pages, {len(s.urls)} in sitemap'


# newsstand: one plain page per item
STAND_CSS = ('body{margin:0;background:#fafaf8;color:#0a0a0a;font:18px/1.6 "EB Garamond",Georgia,serif}main{max-width:52rem;margin:0 auto;'
             'padding:2.5rem 1.2rem;display:grid;grid-template-columns:minmax(0,15rem) minmax(0,1fr);gap:2rem}img{width:100%;border:1px solid}'
             'h1{font:700 2rem/1.15 "Playfair Display",Georgia,serif;margin:.2rem 0 .6rem}small,nav{font-family:"Courier Prime",monospace}'
             'a{color:inherit}.go{display:inline-block;margin:1rem .6rem 0 0;padding:.6rem 1.1rem;border:1px solid;text-decoration:none}'
             '.go.on{background:#0a0a0a;color:#fafaf8}nav{padding:1rem 1.2rem;border-bottom:1px solid}@media(max-width:600px){main{grid-template-columns:1fr}'
             'img{max-width:13rem}}')


def stand(out, items, slugs, base='https://newsstand.thevoiceexpress.in', mag='https://emag.thevoiceexpress.in'):
    root = os.path.join(out, 'pub')
    u = lambda v: urllib.parse.urljoin(base + '/', v or '')
    keep, rows = set(), [f'<url><loc>{base}/</loc></url>']

    def put(rel, body):
        p = os.path.join(out, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        old = open(p, encoding='utf-8').read() if os.path.exists(p) else None
        if old != body:
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(body)

    default = os.path.join(out, 'pub', 'card.jpg')
    os.makedirs(root, exist_ok=True)
    if not os.path.exists(default):
        title_card('').save(default, 'JPEG', quality=80, optimize=True)
    for x in items:
        d = os.path.join(root, x['id'])
        keep.add(x['id'])
        os.makedirs(d, exist_ok=True)
        t = str(x.get('title') or x['file']).strip()
        v = hash_of(CARD_V + t) % 10 ** 6
        card = os.path.join(d, f'card-{v}.jpg')
        if not os.path.exists(card):
            for f in os.listdir(d):
                if re.fullmatch(r'card-\d+\.jpg', f):
                    os.remove(os.path.join(d, f))
            title_card(t).save(card, 'JPEG', quality=80, optimize=True)
        here = f'{base}/pub/{x["id"]}/'
        g = re.match(r'gazette_(\d+)\.', x['file'])
        story = slugs.get(int(g.group(1))) if g else None
        canon = f'{mag}/article/{enc(story)}/' if story else here
        by = x.get('byline') or ''
        desc = clip(x.get('description') or x.get('subtitle') or ', '.join(str(c.get('title')) for c in x.get('contents') or []) or t, 300)
        date = when(x.get('date'))
        ld = {'@context': 'https://schema.org', '@type': 'PublicationIssue' if x.get('type') == 'broadsheet' else 'CreativeWork',
              'name': t, 'url': here, 'description': desc, 'image': f'{here}card-{v}.jpg', 'publisher': {'@type': 'NewsMediaOrganization', 'name': SITE, 'url': mag + '/'}}
        if date:
            ld['datePublished'] = date.date().isoformat()
        meta = ''.join(f'<meta property="{k}" content="{esc(c)}">\n' for k, c in (
            ('og:site_name', SITE), ('og:type', 'article'), ('og:title', t), ('og:description', desc), ('og:url', here),
            ('og:image', f'{here}card-{v}.jpg'), ('og:image:width', 1200), ('og:image:height', 630)))
        read = f'<a class="go" href="{esc(canon)}">Article page</a>' if story else ''
        inside = ''.join(f'<li>{esc(c.get("title"))}</li>' for c in x.get('contents') or [])
        put(f'pub/{x["id"]}/index.html', f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t)} — {SITE}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
{meta}<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/logo.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>
<style>{STAND_CSS}</style>
</head>
<body>
<nav><a href="/">{SITE} Stand</a></nav>
<main>
<div>{f'<img src="{esc(u(x["cover"]))}" alt="">' if x.get("cover") else ""}</div>
<div><small>{esc(str(x.get("type") or "").capitalize())}{" · " + date.strftime("%-d %B %Y") if date else ""}</small>
<h1>{esc(t)}</h1>
{f"<p>{esc(by)}</p>" if by else ""}
<p>{esc(desc)}</p>
<a class="go on" href="/#/read/{esc(x["id"])}">Read now</a><a class="go" href="/#/pub/{esc(x["id"])}">Open on the stand</a>{read}
{f"<ul>{inside}</ul>" if inside else ""}</div>
</main>
</body>
</html>
''')
        if not story:
            rows.append(f'<url><loc>{esc(here)}</loc>' + (f'<lastmod>{date.date().isoformat()}</lastmod>' if date else '') + '</url>')
    # gone from the shelf
    for n in os.listdir(root):
        d = os.path.join(root, n)
        if n not in keep and os.path.isdir(d):
            for f in os.listdir(d):
                if f == 'index.html' or re.fullmatch(r'card-\d+\.jpg', f):
                    os.remove(os.path.join(d, f))
            if not os.listdir(d):
                os.rmdir(d)
    put('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(rows) + '\n</urlset>\n')
    put('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n')
    return len(keep)
