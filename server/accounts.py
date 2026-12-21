"""Accounts and track grants. Passwords and session tokens are never stored in plaintext."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager


class AccountError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


@contextmanager
def database(root):
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / '.accounts.sqlite3', timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.executescript('''
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE,
                password TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS shares(path TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY(path,user_id));
            CREATE TABLE IF NOT EXISTS attempts(address TEXT PRIMARY KEY, started INTEGER NOT NULL, count INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS playlists(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS playlist_tracks(playlist_id TEXT NOT NULL, path TEXT NOT NULL, position INTEGER NOT NULL,
                PRIMARY KEY(playlist_id,path));
            CREATE TABLE IF NOT EXISTS playlist_shares(playlist_id TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY(playlist_id,user_id));
            CREATE TABLE IF NOT EXISTS listening(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,path TEXT NOT NULL,ms INTEGER NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS listening_user ON listening(user_id,updated);
            CREATE TABLE IF NOT EXISTS playback_presence(user_id TEXT NOT NULL,client_id TEXT NOT NULL,path TEXT NOT NULL,playing INTEGER NOT NULL,position_ms INTEGER NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(user_id,client_id));
            CREATE TABLE IF NOT EXISTS upload_audit(path TEXT PRIMARY KEY,user_id TEXT NOT NULL,created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS playlist_covers(playlist_id TEXT PRIMARY KEY, color TEXT NOT NULL);
        ''')
        yield db
        db.commit()
    finally:
        db.close()


def public(user):
    return {'id': user['id'], 'username': user['username'], 'admin': bool(user['admin'])}


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def sign_in(root, username, password, register, address):
    if not isinstance(username, str) or not isinstance(password, str):
        raise AccountError(400, 'Укажите логин и пароль')
    username = username.strip()
    if len(password.encode()) > 1024:
        raise AccountError(400, 'Слишком длинный пароль')
    now = int(time.time())
    # Commit failed attempts too; do not allow exceptions to roll back throttling.
    with database(root) as db:
        attempt = db.execute('SELECT * FROM attempts WHERE address=?', (address,)).fetchone()
        if attempt and now - attempt['started'] < 900 and attempt['count'] >= 20:
            raise AccountError(429, 'Слишком много попыток. Попробуйте через 15 минут')
        if not attempt or now - attempt['started'] >= 900:
            db.execute('INSERT OR REPLACE INTO attempts VALUES (?,?,1)', (address, now))
        else:
            db.execute('UPDATE attempts SET count=count+1 WHERE address=?', (address,))
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        if register:
            if not re.fullmatch(r'[A-Za-z0-9_\-]{3,32}', username) or len(password) < 8:
                raise AccountError(400, 'Логин: 3–32 латинских буквы, цифры, _ или -. Пароль: от 8 символов')
            salt = secrets.token_hex(16)
            admin = db.execute('SELECT count(*) FROM users').fetchone()[0] == 0
            try:
                db.execute('INSERT INTO users VALUES (?,?,?,?)', (secrets.token_hex(16), username, salt + ':' + digest(password, salt), admin))
            except sqlite3.IntegrityError:
                raise AccountError(409, 'Этот логин уже занят')
        user = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        salt, expected = (user['password'] if user else '0' * 32 + ':' + '0' * 128).split(':')
        if not hmac.compare_digest(digest(password, salt), expected) or not user:
            raise AccountError(401, 'Неверный логин или пароль')
        token = secrets.token_urlsafe(32)
        db.execute('DELETE FROM sessions WHERE expires<?', (now,))
        db.execute('INSERT INTO sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), user['id'], now + 30 * 86400))
        db.execute('DELETE FROM attempts WHERE address=?', (address,))
        return public(user), token


def session_user(root, token):
    if not token:
        return None
    with database(root) as db:
        user = db.execute('SELECT u.* FROM users u JOIN sessions s ON u.id=s.user_id WHERE s.hash=? AND s.expires>?',
                          (hashlib.sha256(token.encode()).hexdigest(), int(time.time()))).fetchone()
        return public(user) if user else None


def logout(root, token):
    with database(root) as db:
        db.execute('DELETE FROM sessions WHERE hash=?', (hashlib.sha256(token.encode()).hexdigest(),))


def account_settings(root, user, body=None):
    if not user:
        raise AccountError(401, 'Войдите в аккаунт')
    with database(root) as db:
        if body is not None:
            db.execute('BEGIN IMMEDIATE')
            action = body.get('action')
            if not isinstance(action, str):
                raise AccountError(400, 'Некорректное действие')
            if action == 'logout_all':
                db.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
            elif action in {'password', 'reset_password'}:
                target = user['id']
                if action == 'reset_password':
                    if not user['admin']:
                        raise AccountError(403, 'Требуются права администратора')
                    target = body.get('userId')
                    if not isinstance(target, str) or not db.execute('SELECT 1 FROM users WHERE id=?', (target,)).fetchone():
                        raise AccountError(404, 'Пользователь не найден')
                # Require the caller's current password for both password changes and administrator resets.
                current = body.get('currentPassword')
                row = db.execute('SELECT password FROM users WHERE id=?', (user['id'],)).fetchone()
                salt, expected = row[0].split(':')
                if not isinstance(current, str) or len(current.encode()) > 1024 or not hmac.compare_digest(digest(current, salt), expected):
                    raise AccountError(403, 'Неверный текущий пароль')
                password = body.get('password')
                if not isinstance(password, str) or not 8 <= len(password) or len(password.encode()) > 1024:
                    raise AccountError(400, 'Пароль: от 8 символов, не более 1024 байт')
                salt = secrets.token_hex(16)
                db.execute('UPDATE users SET password=? WHERE id=?', (salt + ':' + digest(password, salt), target))
                db.execute('DELETE FROM sessions WHERE user_id=?', (target,))
            else:
                raise AccountError(400, 'Неизвестное действие')
        users = [dict(r) for r in db.execute('SELECT id,username,admin FROM users ORDER BY username')] if user['admin'] else []
        sessions = db.execute('SELECT count(*) FROM sessions WHERE user_id=? AND expires>?', (user['id'], int(time.time()))).fetchone()[0]
        return {'user': user, 'users': users, 'sessions': sessions}


def playlist_grants(db, user):
    # Sharing a playlist cannot re-share someone else's tracks.
    rows = db.execute('''SELECT t.path,p.user_id,u.admin FROM playlist_tracks t
        JOIN playlists p ON p.id=t.playlist_id JOIN users u ON u.id=p.user_id
        JOIN playlist_shares s ON s.playlist_id=p.id WHERE s.user_id=?''', (user['id'],))
    return {r['path'] for r in rows if can_manage({'id': r['user_id'], 'admin': r['admin']}, r['path'])}


def owner(path):
    parts = path.split('/')
    return parts[1] if len(parts) >= 3 and parts[0] == 'users' else None


def can_manage(user, path):
    return bool(user and (owner(path) == user['id'] or (owner(path) is None and user['admin'])))


def visible(root, user, path):
    if not user or any(p in {'', '.', '..'} or p.startswith('.') for p in path.split('/')):
        return False
    if owner(path) == user['id'] or (owner(path) is None and user['admin']):
        return True
    with database(root) as db:
        return db.execute('SELECT 1 FROM shares WHERE path=? AND user_id=?', (path, user['id'])).fetchone() is not None or path in playlist_grants(db, user)


def library(root, user, files):
    with database(root) as db:
        granted = {r[0] for r in db.execute('SELECT path FROM shares WHERE user_id=?', (user['id'],))}
        granted |= playlist_grants(db, user)
        names = {r['id']: r['username'] for r in db.execute('SELECT id, username FROM users')}
        administrator = db.execute('SELECT username FROM users WHERE admin=1 LIMIT 1').fetchone()
    return [{**f, 'access': 'mine' if can_manage(user, f['path']) else 'shared',
             'ownerName': names.get(owner(f['path']), administrator['username'] if administrator and owner(f['path']) is None else ''),
             'canManage': can_manage(user, f['path'])}
            for f in files if can_manage(user, f['path']) or f['path'] in granted]


def shares(root, user, path, recipients=None):
    if not can_manage(user, path):
        raise AccountError(403, 'Делиться треком может только его владелец')
    with database(root) as db:
        users = [dict(r) for r in db.execute('SELECT id,username FROM users WHERE id!=? ORDER BY username', (user['id'],))]
        if recipients is not None:
            if not isinstance(recipients, list) or any(not isinstance(i, str) for i in recipients) or not set(recipients) <= {u['id'] for u in users}:
                raise AccountError(400, 'Неизвестный пользователь')
            db.execute('DELETE FROM shares WHERE path=?', (path,))
            db.executemany('INSERT INTO shares VALUES (?,?)', [(path, i) for i in set(recipients)])
        selected = [r[0] for r in db.execute('SELECT user_id FROM shares WHERE path=?', (path,))]
    return {'users': users, 'selected': selected}


def playlists(root, user, allowed_paths, body=None):
    """Explicit playlist shares grant owner tracks; revoked/missing tracks are filtered on read."""
    with database(root) as db:
        if body is not None:
            db.execute('BEGIN IMMEDIATE')
            action = body.get('action')
            name = body.get('name')
            path = body.get('path')
            if not isinstance(action, str) or (path is not None and not isinstance(path, str)):
                raise AccountError(400, 'Некорректное действие или трек')
            if action in {'create', 'rename'}:
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
                    raise AccountError(400, 'Название плейлиста: от 1 до 80 символов')
                name = name.strip()
            if action in {'add', 'remove'} and not isinstance(path, str):
                raise AccountError(400, 'Укажите трек')
            if (action == 'add' or (action == 'create' and path is not None)) and path not in allowed_paths:
                raise AccountError(404, 'Трек не найден или недоступен')
            if action == 'create':
                identifier = secrets.token_hex(16)
                db.execute('INSERT INTO playlists VALUES (?,?,?)', (identifier, user['id'], name))
                if path is not None:
                    db.execute('INSERT INTO playlist_tracks VALUES (?,?,0)', (identifier, path))
            else:
                identifier = body.get('id')
                if not isinstance(identifier, str) or not db.execute('SELECT 1 FROM playlists WHERE id=? AND user_id=?', (identifier, user['id'])).fetchone():
                    raise AccountError(404, 'Плейлист не найден')
                if action == 'rename':
                    db.execute('UPDATE playlists SET name=? WHERE id=?', (name, identifier))
                elif action == 'delete':
                    db.execute('DELETE FROM playlist_shares WHERE playlist_id=?', (identifier,))
                    db.execute('DELETE FROM playlist_covers WHERE playlist_id=?', (identifier,))
                    db.execute('DELETE FROM playlist_tracks WHERE playlist_id=?', (identifier,))
                    db.execute('DELETE FROM playlists WHERE id=?', (identifier,))
                elif action == 'add':
                    position = db.execute('SELECT COALESCE(MAX(position),-1)+1 FROM playlist_tracks WHERE playlist_id=?', (identifier,)).fetchone()[0]
                    db.execute('INSERT OR IGNORE INTO playlist_tracks VALUES (?,?,?)', (identifier, path, position))
                elif action == 'remove':
                    db.execute('DELETE FROM playlist_tracks WHERE playlist_id=? AND path=?', (identifier, path))
                elif action == 'cover':
                    color = body.get('color')
                    if not isinstance(color, str) or color not in {'blue', 'purple', 'green', 'orange', 'pink', 'slate'}:
                        raise AccountError(400, 'Неизвестная обложка')
                    db.execute('INSERT OR REPLACE INTO playlist_covers VALUES (?,?)', (identifier, color))
                elif action == 'reorder':
                    paths = body.get('paths')
                    previous = [r[0] for r in db.execute('SELECT path FROM playlist_tracks WHERE playlist_id=? ORDER BY position', (identifier,))]
                    shown = [p for p in previous if p in allowed_paths]
                    if not isinstance(paths, list) or any(not isinstance(p, str) for p in paths) or len(paths) != len(set(paths)) or set(paths) != set(shown):
                        raise AccountError(400, 'Список треков изменился. Обновите плейлист')
                    ordered = paths + [p for p in previous if p not in allowed_paths]
                    db.executemany('UPDATE playlist_tracks SET position=? WHERE playlist_id=? AND path=?', [(i, identifier, p) for i, p in enumerate(ordered)])
                elif action == 'share':
                    recipients = body.get('selected')
                    known = {r[0] for r in db.execute('SELECT id FROM users WHERE id!=?', (user['id'],))}
                    if not isinstance(recipients, list) or any(not isinstance(i, str) for i in recipients) or not set(recipients) <= known:
                        raise AccountError(400, 'Неизвестный пользователь')
                    db.execute('DELETE FROM playlist_shares WHERE playlist_id=?', (identifier,))
                    db.executemany('INSERT INTO playlist_shares VALUES (?,?)', [(identifier, i) for i in set(recipients)])
                else:
                    raise AccountError(400, 'Неизвестное действие')
        records = []
        for row in db.execute('''SELECT p.id,p.name,p.user_id,u.username FROM playlists p JOIN users u ON u.id=p.user_id
                WHERE p.user_id=? OR EXISTS(SELECT 1 FROM playlist_shares s WHERE s.playlist_id=p.id AND s.user_id=?)
                ORDER BY p.name COLLATE NOCASE,p.id''', (user['id'], user['id'])):
            paths = [track[0] for track in db.execute('SELECT path FROM playlist_tracks WHERE playlist_id=? ORDER BY position', (row['id'],)) if track[0] in allowed_paths]
            mine = row['user_id'] == user['id']
            cover = db.execute('SELECT color FROM playlist_covers WHERE playlist_id=?', (row['id'],)).fetchone()
            selected = [r[0] for r in db.execute('SELECT user_id FROM playlist_shares WHERE playlist_id=?', (row['id'],))] if mine else []
            records.append({'id': row['id'], 'name': row['name'], 'paths': paths, 'canManage': mine, 'ownerName': row['username'], 'cover': cover[0] if cover else 'blue', 'selected': selected})
        return {'playlists': records}


def is_panel_admin(user):
    return bool(user and user['admin'] and user['username'].lower() == 'povstanec')


def bulk_share(root, user, paths, recipients):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 1000 or any(not isinstance(p, str) or not can_manage(user,p) for p in paths):
        raise AccountError(403, 'Выберите от 1 до 1000 собственных треков')
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        known = {r[0] for r in db.execute('SELECT id FROM users WHERE id!=?', (user['id'],))}
        if not isinstance(recipients,list) or any(not isinstance(i,str) for i in recipients) or not set(recipients) <= known:
            raise AccountError(400,'Неизвестный пользователь')
        for path in set(paths):
            db.execute('DELETE FROM shares WHERE path=?',(path,))
            db.executemany('INSERT INTO shares VALUES (?,?)',[(path,i) for i in set(recipients)])
    return {'ok': True}


def report_listen(root,user,body):
    identifier,path,ms = body.get('id'),body.get('path'),body.get('ms')
    if not isinstance(identifier,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{16,80}',identifier) or not isinstance(path,str) or type(ms) is not int or ms < 0:
        raise AccountError(400,'Некорректное прослушивание')
    now=int(time.time()*1000)
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM listening WHERE id=?',(identifier,)).fetchone()
        if row and (row['user_id']!=user['id'] or row['path']!=path):
            raise AccountError(409,'Другая сессия прослушивания')
        if ms > (now-row['created']+15000 if row else 15000):
            raise AccountError(400,'Недопустимая длительность')
        if row:
            db.execute('UPDATE listening SET ms=MAX(ms,?),updated=? WHERE id=?',(ms,now,identifier))
        else:
            db.execute('INSERT INTO listening VALUES (?,?,?,?,?,?)',(identifier,user['id'],path,ms,now,now))
    return {'ok':True}


def report_playback_presence(root, user, body):
    client_id, path, playing, position = body.get('clientId'), body.get('path'), body.get('playing'), body.get('positionMs')
    if not isinstance(client_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{16,80}', client_id):
        raise AccountError(400, 'Некорректный идентификатор плеера')
    if path is None:
        if playing is not False:
            raise AccountError(400, 'Некорректное состояние плеера')
        with database(root) as db:
            db.execute('DELETE FROM playback_presence WHERE user_id=? AND client_id=?', (user['id'], client_id))
        return {'ok': True}
    if (not isinstance(path, str) or type(playing) is not bool or type(position) is not int
            or position < 0 or position > 7 * 24 * 60 * 60 * 1000):
        raise AccountError(400, 'Некорректное состояние плеера')
    if not visible(root, user, path):
        raise AccountError(404, 'Трек недоступен')
    now = int(time.time() * 1000)
    with database(root) as db:
        db.execute('DELETE FROM playback_presence WHERE updated<?', (now - 24 * 60 * 60 * 1000,))
        db.execute('''INSERT INTO playback_presence VALUES (?,?,?,?,?,?)
            ON CONFLICT(user_id,client_id) DO UPDATE SET path=excluded.path,playing=excluded.playing,
            position_ms=excluded.position_ms,updated=excluded.updated''',
            (user['id'], client_id, path, int(playing), position, now))
    return {'ok': True}


def current_listening(root, user):
    if not is_panel_admin(user):
        raise AccountError(403, 'Доступ только для povstanec')
    cutoff = int(time.time() * 1000) - 45_000
    with database(root) as db:
        rows = db.execute('''SELECT u.id AS user_id,u.username,p.path,p.playing,p.position_ms,p.updated
            FROM playback_presence p JOIN users u ON u.id=p.user_id WHERE p.updated>=?
            ORDER BY p.updated DESC''', (cutoff,)).fetchall()
    latest = {}
    for row in rows:
        latest.setdefault(row['user_id'], dict(row))
    return list(latest.values())


def listening_stats(root,user,all_users=False):
    if all_users and not is_panel_admin(user):
        raise AccountError(403,'Доступ только для povstanec')
    with database(root) as db:
        condition='' if all_users else 'WHERE l.user_id=?'
        args=() if all_users else (user['id'],)
        rows=[dict(r) for r in db.execute('SELECT u.username,l.user_id,l.path,SUM(l.ms) AS ms,SUM(CASE WHEN l.ms>=10000 THEN 1 ELSE 0 END) AS plays,MAX(l.updated) AS lastPlayed FROM listening l JOIN users u ON u.id=l.user_id '+condition+' GROUP BY l.user_id,l.path ORDER BY ms DESC',args)]
        users=[dict(r) for r in db.execute('SELECT id,username FROM users ORDER BY username')] if all_users else []
    return {'rows':rows,'users':users,'since':'Статистика учитывает веб-прослушивания после включения функции. Прослушивание засчитывается от 10 секунд.'}
