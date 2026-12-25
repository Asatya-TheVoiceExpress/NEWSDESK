import os

from ve.paths import ROOT


def load(path=None):
    """.env -> os.environ (no override)."""
    path = path or os.path.join(ROOT, '.env')
    try:
        fh = open(path, encoding='utf-8')
    except OSError:
        return
    with fh:
        for ln in fh:
            ln = ln.strip()
            if not ln or ln.startswith('#') or '=' not in ln:
                continue
            k, v = ln.split('=', 1)
            k, v = k.strip(), v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
                v = v[1:-1]
            os.environ.setdefault(k, v)
