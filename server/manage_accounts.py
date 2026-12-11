"""Local administrator recovery. Requires filesystem access to the private account DB."""
import argparse
import getpass
from pathlib import Path
import secrets
import accounts


def main():
    parser = argparse.ArgumentParser(description='Reset an existing account password and revoke its sessions')
    parser.add_argument('--root', default='/srv/music')
    parser.add_argument('--user', required=True)
    args = parser.parse_args()
    root = Path(args.root).resolve(strict=True)
    if not (root / '.accounts.sqlite3').is_file():
        parser.error('Account database not found')
    with accounts.database(root) as db:
        row = db.execute('SELECT id FROM users WHERE username=?', (args.user,)).fetchone()
        if not row:
            parser.error('Account not found')
        identifier = row[0]
    password = getpass.getpass('New password (at least 8 characters): ')
    if len(password) < 8 or len(password.encode()) > 1024:
        parser.error('Password must contain at least 8 characters and at most 1024 bytes')
    if password != getpass.getpass('Repeat new password: '):
        parser.error('Passwords do not match')
    salt = secrets.token_hex(16)
    with accounts.database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE users SET password=? WHERE id=?', (salt + ':' + accounts.digest(password, salt), identifier))
        db.execute('DELETE FROM sessions WHERE user_id=?', (identifier,))
    print('Password changed. All sessions for this account have been revoked.')


if __name__ == '__main__':
    main()
