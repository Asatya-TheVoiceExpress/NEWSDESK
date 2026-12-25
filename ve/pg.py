import re
import sqlite3
import threading
import time
from decimal import Decimal
from functools import lru_cache

import psycopg
from psycopg.adapt import Dumper, Loader

NOW = "to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS')"


class Row:
    """sqlite3.Row lookalike."""
    __slots__ = ('_k', '_v')

    def __init__(self, keys, vals):
        self._k, self._v = keys, tuple(vals)

    def keys(self):
        return list(self._k)

    def __getitem__(self, i):
        if isinstance(i, str):
            try:
                return self._v[self._k.index(i)]
            except ValueError:
                raise IndexError(f'No item with that key: {i}')
        return self._v[i]

    def __iter__(self):
        return iter(self._v)

    def __len__(self):
        return len(self._v)

    def __eq__(self, o):
        return tuple(self) == tuple(o)

    def __hash__(self):
        return hash(self._v)

    def __repr__(self):
        return f'Row({dict(zip(self._k, self._v))})'


def _rows(cur):
    keys = [d.name for d in cur.description] if cur.description else []
    return lambda vals: Row(keys, vals)


# params -> untyped literals (sqlite-ish coercion)
class _Quoted(Dumper):
    oid = 0

    def dump(self, obj):
        return self._s(obj).encode()

    def quote(self, obj):
        return b"'" + self.dump(obj) + b"'"

    @staticmethod
    def _s(obj):
        return str(obj)


class _BoolQuoted(_Quoted):
    @staticmethod
    def _s(obj):
        return '1' if obj else '0'


class _Num(Loader):
    def load(self, data):
        d = Decimal(bytes(data).decode())
        return int(d) if d == d.to_integral_value() else float(d)


# sqlite dialect -> pg
_LIT = re.compile(r"'(?:[^']|'')*'")
_RAW = [
    (re.compile(r"strftime\(\s*'%Y-%m'\s*,\s*([^)]+)\)", re.I), r'substr(\1,1,7)'),
    (re.compile(r"strftime\(\s*'%Y'\s*,\s*([^)]+)\)", re.I), r'substr(\1,1,4)'),
    (re.compile(r"\(julianday\('now'\)\s*-\s*julianday\((\w+)\)\)", re.I),
     r"(EXTRACT(EPOCH FROM (now() AT TIME ZONE 'UTC' - CAST(\1 AS timestamp)))/86400.0)"),
    (re.compile(r"FROM\s+sqlite_master\s+WHERE", re.I),
     "FROM (SELECT table_name AS name, 'table' AS type FROM information_schema.tables "
     "WHERE table_schema=current_schema()) sm WHERE"),
]
_CODE = [
    (re.compile(r'(?<![\w.])date\(([^()]+)\)', re.I), r'substr(\1,1,10)'),
    (re.compile(r'\blast_insert_rowid\(\)', re.I), 'lastval()'),
    (re.compile(r'\bgroup_concat\(([^()]+)\)', re.I), r"string_agg(CAST(\1 AS TEXT), ',')"),
    (re.compile(r'([\w.]+)\s*=\s*\?\s+COLLATE\s+NOCASE', re.I), r'lower(\1)=lower(?)'),
    (re.compile(r'\bLIKE\b', re.I), 'ILIKE'),
    (re.compile(r'\bCURRENT_TIMESTAMP\b', re.I), NOW),
]
_IGNORE = re.compile(r'^\s*INSERT\s+OR\s+IGNORE\s+INTO\b', re.I)
_RETURNING = re.compile(r'\bRETURNING\b', re.I)


@lru_cache(maxsize=4096)
def translate(sql, has_params):
    if re.search(r'\b(INSERT|UPDATE)\s+OR\s+(REPLACE|IGNORE)\b', sql, re.I) and not _IGNORE.match(sql):
        raise NotImplementedError('pg: rewrite OR REPLACE / UPDATE OR IGNORE: ' + sql[:80])
    for rx, rep in _RAW:
        sql = rx.sub(rep, sql)
    lits = []

    def keep(m):
        lits.append(m.group(0))
        return f'\x00{len(lits) - 1}\x00'

    code = _LIT.sub(keep, sql)
    ignore = bool(_IGNORE.match(code))
    if ignore:
        code = _IGNORE.sub('INSERT INTO', code, count=1)
    for rx, rep in _CODE:
        code = rx.sub(rep, code)
    if has_params:
        code = code.replace('%', '%%').replace('?', '%s')
    if ignore:
        m = _RETURNING.search(code)
        code = (code[:m.start()] + 'ON CONFLICT DO NOTHING ' + code[m.start():]) if m \
            else code.rstrip().rstrip(';') + ' ON CONFLICT DO NOTHING'
    def back(m):
        s = lits[int(m.group(1))]
        return s.replace('%', '%%') if has_params else s

    return re.sub(r'\x00(\d+)\x00', back, code)


class _Static:
    """canned result."""

    def __init__(self, keys=(), rows=()):
        self.description = [type('C', (), {'name': k})() for k in keys] or None
        self._rows = [Row(list(keys), r) for r in rows]
        self.rowcount = len(self._rows)
        self.lastrowid = None

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        r, self._rows = self._rows, []
        return r

    def fetchmany(self, n=1):
        r, self._rows = self._rows[:n], self._rows[n:]
        return r

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        pass


_PRAGMA_INFO = re.compile(r'^\s*PRAGMA\s+table_info\(\s*["\']?(\w+)["\']?\s*\)\s*;?\s*$', re.I)
_PRAGMA = re.compile(r'^\s*PRAGMA\b', re.I)


def _err(e, q):
    # pg err -> sqlite3 err
    kind = sqlite3.IntegrityError if isinstance(e, psycopg.IntegrityError) else sqlite3.OperationalError
    return kind(f'{e} [{q[:200]}]')


class _Cur:
    """cursor + lastrowid."""

    def __init__(self, cur, conn):
        self._cur, self._conn = cur, conn

    @property
    def lastrowid(self):
        try:
            return self._conn.execute('SELECT lastval()').fetchone()[0]
        except psycopg.Error:
            return None

    def __iter__(self):
        return iter(self._cur)

    def __getattr__(self, k):
        return getattr(self._cur, k)


class Connection:
    """pg conn w/ sqlite3 api."""

    def __init__(self, url, raw=None):
        self._url = url
        self._c = raw or psycopg.connect(url, autocommit=True, cursor_factory=psycopg.ClientCursor,
                                         row_factory=_rows, keepalives=1, keepalives_idle=30)
        a = self._c.adapters
        for t in (int, float, Decimal):
            a.register_dumper(t, _Quoted)
        a.register_dumper(bool, _BoolQuoted)
        a.register_loader('numeric', _Num)
        self.row_factory = None

    def _pragma(self, sql):
        m = _PRAGMA_INFO.match(sql)
        if not m:
            return _Static()
        t = m.group(1).lower()
        rows = self._c.execute(
            "SELECT c.ordinal_position-1, c.column_name, upper(c.data_type), "
            "CASE WHEN c.is_nullable='NO' THEN 1 ELSE 0 END, c.column_default, "
            "COALESCE((SELECT k.ordinal_position FROM information_schema.table_constraints tc "
            " JOIN information_schema.key_column_usage k ON k.constraint_name=tc.constraint_name "
            " AND k.table_schema=tc.table_schema "
            " WHERE tc.table_schema=current_schema() AND tc.table_name=c.table_name "
            " AND tc.constraint_type='PRIMARY KEY' AND k.column_name=c.column_name),0) "
            "FROM information_schema.columns c WHERE c.table_schema=current_schema() "
            "AND c.table_name=%s ORDER BY c.ordinal_position", [t]).fetchall()
        return _Static(('cid', 'name', 'type', 'notnull', 'dflt_value', 'pk'), [tuple(r) for r in rows])

    def execute(self, sql, params=None):
        if _PRAGMA.match(sql):
            return self._pragma(sql)
        if params is not None and not isinstance(params, (list, tuple, dict)):
            params = list(params)
        has = bool(params)
        q = translate(sql, has)
        try:
            return _Cur(self._c.execute(q, params if has else None), self._c)
        except psycopg.OperationalError as e:
            if not (self._c.closed or self._c.broken):
                raise _err(e, q) from e
            # dead pooled conn -> retry once
            self._c = Connection(self._url)._c
            try:
                return _Cur(self._c.execute(q, params if has else None), self._c)
            except psycopg.Error as e2:
                raise _err(e2, q) from e2
        except psycopg.Error as e:
            raise _err(e, q) from e

    def executemany(self, sql, seq):
        cur = self._c.cursor()
        try:
            cur.executemany(translate(sql, True), list(seq))
        except psycopg.Error as e:
            raise _err(e, sql) from e
        return cur

    def executescript(self, script):
        self._c.execute(script)

    def cursor(self):
        return self

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        # back to pool
        c, self._c = self._c, None
        if c is None:
            return
        if c.closed or c.broken or len(_POOL) >= _POOL_MAX:
            c.close()
            return
        with _LOCK:
            _POOL.append((c, self._url, time.monotonic()))

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_POOL, _POOL_MAX, _IDLE = [], 8, 240
_LOCK = threading.Lock()


def connect(url):
    now = time.monotonic()
    while True:
        with _LOCK:
            item = _POOL.pop() if _POOL else None
        if not item:
            return Connection(url)
        c, u, t = item
        if u != url or c.closed or c.broken or now - t > _IDLE:
            c.close()
            continue
        return Connection(url, raw=c)
