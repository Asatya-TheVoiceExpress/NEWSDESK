"""Bundled fonts (static/fonts/vendor, OFL). PDF: embedded subsets. HTML: links."""
from __future__ import annotations

import base64
import functools
import hashlib
import html as _html
import io
import os
import re

VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static', 'fonts', 'vendor')
LINK_BASE = '../fonts/vendor/'

DEVA_RANGE = 'U+0900-097F,U+1CD0-1CFF,U+A8E0-A8FF,U+200C-200D,U+25CC'
_SERIF_DEVA = 'NotoSerifDevanagari-wdth-wght.woff2'
_SANS_DEVA = 'NotoSansDevanagari-wdth-wght.woff2'

# family -> ([(style, weight, file)], deva file)
FAMILIES = {
    'Playfair Display':   ([('normal', '400 900', 'PlayfairDisplay-wght.woff2'),
                            ('italic', '400 900', 'PlayfairDisplay-Italic-wght.woff2')], _SERIF_DEVA),
    'EB Garamond':        ([('normal', '400 800', 'EBGaramond-wght.woff2'),
                            ('italic', '400 800', 'EBGaramond-Italic-wght.woff2')], _SERIF_DEVA),
    'Cormorant Garamond': ([('normal', '300 700', 'CormorantGaramond-wght.woff2'),
                            ('italic', '300 700', 'CormorantGaramond-Italic-wght.woff2')], _SERIF_DEVA),
    'Montserrat':         ([('normal', '100 900', 'Montserrat-wght.woff2'),
                            ('italic', '100 900', 'Montserrat-Italic-wght.woff2')], _SANS_DEVA),
    'Courier Prime':      ([('normal', '400', 'CourierPrime-Regular.woff2'),
                            ('normal', '700', 'CourierPrime-Bold.woff2'),
                            ('italic', '400', 'CourierPrime-Italic.woff2'),
                            ('italic', '700', 'CourierPrime-BoldItalic.woff2')], _SANS_DEVA),
    'IBM Plex Mono':      ([('normal', '300', 'IBMPlexMono-Light.woff2'),
                            ('normal', '400', 'IBMPlexMono-Regular.woff2'),
                            ('normal', '500', 'IBMPlexMono-Medium.woff2')], _SANS_DEVA),
    'Pirata One':         ([('normal', '400', 'PirataOne-Regular.woff2')], _SERIF_DEVA),
    'Noto Serif Devanagari': ([('normal', '100 900', _SERIF_DEVA)], None),
    'Noto Sans Devanagari':  ([('normal', '100 900', _SANS_DEVA)], None),
}
_ALIASES = {'Georgia': 'EB Garamond', 'Times New Roman': 'EB Garamond', 'Courier New': 'Courier Prime'}
for _alias, _real in _ALIASES.items():
    FAMILIES[_alias] = FAMILIES[_real]

# kept features
_FEATURES = ['kern', 'liga', 'clig', 'calt', 'ccmp', 'locl', 'mark', 'mkmk', 'onum', 'lnum', 'pnum',
             'tnum', 'smcp', 'c2sc', 'frac', 'sups', 'subs', 'ordn', 'case',
             'abvf', 'abvm', 'abvs', 'akhn', 'blwf', 'blwm', 'blws', 'cjct', 'half', 'haln', 'nukt',
             'pres', 'psts', 'rkrf', 'rphf', 'vatu', 'pref', 'cfar', 'init', 'dist']

# always kept
_BASE = set(range(0x20, 0x7F)) | set(range(0xA0, 0x180)) | set(range(0x2010, 0x2070)) | {0x20B9, 0x2116, 0x2122, 0x25CF, 0x25A0, 0x2666, 0x2022, 0xB6}
_DEVA = set(range(0x0900, 0x0980)) | {0x200C, 0x200D, 0x25CC}

_GOOGLE_LINK = re.compile(r'<link\b[^>]*fonts\.(?:googleapis|gstatic)\.com[^>]*>', re.I)
_GOOGLE_IMPORT = re.compile(r"@import\s+url\(\s*['\"]?https://fonts\.googleapis\.com[^)]*\)\s*;?", re.I)
_OWN_BLOCK = re.compile(r'/\*ve-fonts\*/.*?/\*/ve-fonts\*/', re.S)
_TAGS = re.compile(r'<(script|style)\b.*?</\1>|<[^>]+>', re.S | re.I)
_CSS_CONTENT = re.compile(r'content\s*:\s*(["\'])(.*?)\1')


def available() -> bool:
    return os.path.isfile(os.path.join(VENDOR, 'EBGaramond-wght.woff2'))


def _text_codepoints(doc: str) -> set:
    text = _html.unescape(_TAGS.sub(' ', doc))
    cps = {ord(c) for c in text}
    for _q, val in _CSS_CONTENT.findall(doc):
        cps |= {ord(c) for c in _html.unescape(val)}
    return cps


@functools.lru_cache(maxsize=256)
def _subset_b64(fname: str, cps_key: frozenset | None) -> str:
    path = os.path.join(VENDOR, fname)
    if cps_key is None:
        with open(path, 'rb') as fh:
            return base64.b64encode(fh.read()).decode()
    import logging
    from fontTools import subset
    logging.getLogger('fontTools.subset').setLevel(logging.ERROR)
    from fontTools.ttLib import TTFont
    font = TTFont(path)
    opts = subset.Options()
    opts.layout_features = _FEATURES
    opts.name_IDs = ['*']
    opts.notdef_outline = True
    opts.flavor = 'woff2'
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=sorted(cps_key))
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = 'woff2'
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def _src(fname, cps, link):
    if link:
        return f'url({LINK_BASE}{fname}) format("woff2")'
    return f'url(data:font/woff2;base64,{_subset_b64(fname, cps)}) format("woff2")'


def face_css(families=None, text_cps: set | None = None, link: bool = False) -> str:
    """@font-face css. Subset to text_cps, or link=True."""
    if not available():
        return ''
    fams = [f for f in (families or FAMILIES) if f in FAMILIES]
    latin = frozenset((text_cps | _BASE) - _DEVA) if text_cps is not None else None
    has_deva = text_cps is None or bool(text_cps & _DEVA)
    deva = frozenset((text_cps & _DEVA) | {0x20, 0x25CC, 0x200C, 0x200D}) if text_cps is not None else None
    rules = []
    for fam in fams:
        faces, deva_file = FAMILIES[fam]
        is_deva_family = deva_file is None
        for style, weight, fname in faces:
            cps = deva if is_deva_family else latin
            if is_deva_family and not has_deva:
                continue
            rules.append(f'@font-face{{font-family:"{fam}";font-style:{style};font-weight:{weight};'
                         f'src:{_src(fname, cps, link)}}}')
        if deva_file and has_deva:
            # deva = latin descriptors
            src = _src(deva_file, deva, link)
            for style, weight, _f in faces:
                rules.append(f'@font-face{{font-family:"{fam}";font-style:{style};font-weight:{weight};'
                             f'unicode-range:{DEVA_RANGE};src:{src}}}')
    return '/*ve-fonts*/' + '\n'.join(rules) + '/*/ve-fonts*/' if rules else ''


def families_in(doc: str) -> list:
    low = doc.lower()
    used = [f for f in FAMILIES if f.lower() in low]
    used += [f for f in FAMILIES if f.replace(' ', '+').lower() in low and f not in used]
    return used


def localize(doc: str, link: bool = False) -> str:
    """Google Fonts -> bundled."""
    if not available() or not doc:
        return doc
    fams = families_in(doc)
    doc = _GOOGLE_LINK.sub('', doc)
    doc = _GOOGLE_IMPORT.sub('', doc)
    doc = _OWN_BLOCK.sub('', doc)
    if not fams:
        return doc
    css = face_css(fams, _text_codepoints(doc), link=link)
    if not css:
        return doc
    tag = f'<style id="ve-fonts">{css}</style>'
    m = re.search(r'<head[^>]*>', doc, re.I)
    if m:
        return doc[:m.end()] + tag + doc[m.end():]
    return tag + doc


def strip(o):
    """drop inlined font blocks (re-added at render)."""
    if isinstance(o, str):
        return _OWN_BLOCK.sub('', o)
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items()}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def fingerprint() -> str:
    """Fonts hash."""
    h = hashlib.md5()
    for fn in sorted(os.listdir(VENDOR)) if os.path.isdir(VENDOR) else []:
        h.update(fn.encode()); h.update(str(os.path.getsize(os.path.join(VENDOR, fn))).encode())
    return h.hexdigest()[:10]
