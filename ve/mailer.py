"""SMTP. Cfg: .ve_smtp.json (host, port, security ssl|starttls|none, username, password,
from_name, from_addr, reply_to) or env VE_SMTP_*."""
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(ROOT, '.ve_smtp.json')

_ENV = {
    'host': 'VE_SMTP_HOST', 'port': 'VE_SMTP_PORT', 'security': 'VE_SMTP_SECURITY',
    'username': 'VE_SMTP_USER', 'password': 'VE_SMTP_PASSWORD', 'from_addr': 'VE_SMTP_FROM',
    'from_name': 'VE_SMTP_FROM_NAME', 'reply_to': 'VE_SMTP_REPLY_TO',
}


class NotConfigured(RuntimeError):
    pass


def settings():
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding='utf-8') as fh:
            cfg = json.load(fh) or {}
    for key, env in _ENV.items():
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    cfg.setdefault('from_name', 'The Voice Express')
    cfg.setdefault('from_addr', cfg.get('username'))
    port = int(cfg.get('port') or 0)
    cfg.setdefault('security', 'ssl' if port == 465 else 'starttls')
    cfg['port'] = port or (465 if cfg['security'] == 'ssl' else 587)
    return cfg


def configured():
    cfg = settings()
    return bool(cfg.get('host') and cfg.get('username') and cfg.get('password'))


def _connect(cfg):
    host, port, sec = cfg['host'], cfg['port'], cfg['security'].lower()
    ctx = ssl.create_default_context()
    if host in ('127.0.0.1', 'localhost'):
        # Bridge self-signed
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    if sec == 'ssl':
        server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30)
    else:
        server = smtplib.SMTP(host, port, timeout=30)
        if sec == 'starttls':
            server.starttls(context=ctx)
    server.login(cfg['username'], cfg['password'])
    return server


def send(to, subject, text, html=None, reply_to=None):
    """Send 1. Raises on fail."""
    cfg = settings()
    if not (cfg.get('host') and cfg.get('username') and cfg.get('password')):
        raise NotConfigured(f'no SMTP settings: add {CONFIG_FILE} or VE_SMTP_* variables')
    msg = EmailMessage()
    msg['From'] = formataddr((cfg['from_name'], cfg['from_addr']))
    msg['To'] = to
    msg['Subject'] = subject
    msg['Message-ID'] = make_msgid(domain=(cfg['from_addr'] or 'localhost').split('@')[-1])
    if reply_to or cfg.get('reply_to'):
        msg['Reply-To'] = reply_to or cfg['reply_to']
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype='html')
    server = _connect(cfg)
    try:
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass


def check():
    """Login test -> (ok, msg)."""
    try:
        cfg = settings()
        if not configured():
            return False, 'not configured'
        server = _connect(cfg)
        server.quit()
        return True, f'logged in to {cfg["host"]}:{cfg["port"]} as {cfg["username"]}'
    except Exception as e:
        return False, str(e)


if __name__ == '__main__':
    import sys
    ok, msg = check()
    print(('OK  ' if ok else 'FAIL ') + msg)
    if ok and len(sys.argv) > 1:
        send(sys.argv[1], 'Voice Express desk mail test',
             'This is a test message from the Voice Express desk.')
        print(f'sent a test message to {sys.argv[1]}')
    sys.exit(0 if ok else 1)
