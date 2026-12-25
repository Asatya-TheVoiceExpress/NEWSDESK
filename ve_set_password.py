#!/usr/bin/env python3
"""python3 ve_set_password.py            list staff
python3 ve_set_password.py <username> set password"""
import getpass
import sys

from werkzeug.security import generate_password_hash

import ve.db as _ve_db
import ve.paths as _ve_paths


def main():
    db = _ve_db.connect(_ve_paths.db_path())
    try:
        if len(sys.argv) < 2:
            for r in db.execute("SELECT username, role FROM users WHERE role IN ('admin','editor','author') ORDER BY role, username"):
                print(f'  {r[1]:<8} {r[0]}')
            return 0
        user = sys.argv[1]
        if not db.execute('SELECT 1 FROM users WHERE username=?', [user]).fetchone():
            sys.exit(f'no user {user}')
        pw = getpass.getpass(f'new password for {user}: ')
        if len(pw) < 12:
            sys.exit('min 12 chars')
        if pw != getpass.getpass('again: '):
            sys.exit('no match')
        db.execute('UPDATE users SET password_hash=? WHERE username=?', [generate_password_hash(pw), user])
        db.commit()
        print(f'{user}: updated')
    finally:
        db.close()


if __name__ == '__main__':
    sys.exit(main())
