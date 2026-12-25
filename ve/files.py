import json
import os

from ve.paths import ROOT

STAND_CFG = os.path.join(ROOT, 'voiceexpressstand', 'config.json')


def base():
    """files url (…/f/) or '' = files ship in site repos."""
    b = os.environ.get('VE_FILES_URL')
    if b is None:
        try:
            with open(STAND_CFG, encoding='utf-8') as fh:
                b = json.load(fh).get('files') or ''
        except (OSError, ValueError):
            b = ''
    b = b.strip()
    return b if not b or b.endswith('/') else b + '/'


def url(key, path=None):
    """key: uploads/x.jpg | media/x.pdf | publications/x.pdf | web/uploads/x.jpg"""
    u = base() + key
    if path and os.path.exists(path):
        u += f'?v={int(os.path.getmtime(path))}'
    return u


def is_page(fn):
    """html stays on site (same-origin iframe)."""
    return fn.lower().endswith(('.html', '.htm'))
