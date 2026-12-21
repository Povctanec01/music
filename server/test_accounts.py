"""Exercise real HTTP authentication and cross-user isolation on disposable data."""
import http.client
import json
import unittest
from unittest.mock import patch
import server
import accounts
import test_server


class AccountsTests(unittest.TestCase):
    def setUp(self):
        test_server.ServerTests.setUp(self)
        enabled = patch.object(server, 'AUTH_ENABLED', True)
        enabled.start()
        self.patches.append(enabled)
        self.alice = self.register('alice')
        self.bob = self.register('bob')

    tearDown = test_server.ServerTests.tearDown

    def request(self, method, path, body=None, token='', headers=None):
        conn = http.client.HTTPConnection(*self.http.server_address, timeout=5)
        hdr = {'Content-Type': 'application/json', **(headers or {})}
        if token:
            hdr['Authorization'] = 'Bearer ' + token
        conn.request(method, path, json.dumps(body).encode() if body is not None else None, hdr)
        r = conn.getresponse()
        result = r.status, dict(r.getheaders()), r.read()
        conn.close()
        return result

    def register(self, username):
        code, _, raw = self.request('POST', '/api/auth/register', {'username': username, 'password': 'test-password-123'})
        self.assertEqual(code, 200, raw)
        return json.loads(raw)

    def private(self):
        path = 'users/' + self.alice['user']['id'] + '/private.mp3'
        file = server.MUSIC_DIR / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'private-audio')
        file.with_suffix('.jpg').write_bytes(b'\xff\xd8' + b'a' * 200)
        server.invalidate_cache()
        return path

    def test_auth_cookie_password_and_revocation(self):
        self.assertTrue(self.alice['user']['admin'])
        self.assertFalse(self.bob['user']['admin'])
        raw = (server.MUSIC_DIR / '.accounts.sqlite3').read_bytes()
        self.assertNotIn(b'test-password-123', raw)
        self.assertNotIn(self.alice['token'].encode(), raw)
        code, headers, raw = self.request('POST', '/api/auth/login', {'username': 'ALICE', 'password': 'test-password-123'})
        self.assertEqual(code, 200)
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        cookie = headers['Set-Cookie'].split(';')[0]
        self.assertEqual(self.request('GET', '/api/library', headers={'Cookie': cookie})[0], 200)
        self.assertEqual(self.request('POST', '/api/auth/logout', {}, headers={'Cookie': cookie})[0], 200)
        self.assertEqual(self.request('GET', '/api/library', headers={'Cookie': cookie})[0], 401)
        self.assertEqual(self.request('POST', '/api/auth/login', {'username': 'alice', 'password': 'wrong'})[0], 401)
        self.assertEqual(self.request('POST', '/api/auth/register', {'username': 'alice', 'password': 'test-password-123'})[0], 409)

    def test_private_grants_revoke_and_common_library(self):
        path = self.private()
        url = '/files/' + path
        for token in ['', 'test-access-token', self.bob['token']]:
            self.assertIn(self.request('GET', url, token=token)[0], (401, 404))
            self.assertIn(self.request('HEAD', url, token=token)[0], (401, 404))
            self.assertIn(self.request('GET', '/api/art/' + path, token=token)[0], (401, 404))
        for user in [self.alice, self.bob]:
            files = json.loads(self.request('GET', '/api/library', token=user['token'])[2])['files']
            self.assertFalse(any(f['access'] == 'common' for f in files))
            self.assertEqual(any(f['path'] == 'трек %.mp3' for f in files), user is self.alice)
            self.assertEqual(any(f['path'] == path for f in files), user is self.alice)
        body = {'path': path, 'selected': [self.bob['user']['id']]}
        self.assertEqual(self.request('POST', '/api/shares', body, self.bob['token'])[0], 403)
        self.assertEqual(self.request('POST', '/api/shares', body, self.alice['token'])[0], 200)
        self.assertEqual(self.request('GET', url, token=self.bob['token'], headers={'Range': 'bytes=0-6'})[2], b'private')
        self.assertEqual(self.request('DELETE', '/api/file/' + path, token=self.bob['token'])[0], 404)
        self.assertEqual(self.request('POST', '/api/shares', {'path': path, 'selected': []}, self.alice['token'])[0], 200)
        self.assertEqual(self.request('GET', url, token=self.bob['token'])[0], 404)

    def test_guest_sync_can_read_legacy_audio_and_cover_only(self):
        legacy = 'трек %.mp3'
        cover = server.MUSIC_DIR / 'трек %.jpg'
        cover.write_bytes(b'\xff\xd8' + b'c' * 200)
        (server.MUSIC_DIR / 'unrelated.jpg').write_bytes(b'private image')
        (server.MUSIC_DIR / 'notes.txt').write_bytes(b'private notes')
        private = self.private()
        encode = server.urllib.parse.quote
        for token in ['', 'test-access-token']:
            code, _, raw = self.request('GET', '/api/library', token=token)
            self.assertEqual(code, 200)
            files = json.loads(raw)['files']
            self.assertEqual({f['path'] for f in files}, {legacy, 'empty.wav'})
            self.assertTrue(all(f['access'] == 'common' and not f['canManage'] for f in files))
            url = '/files/' + encode(legacy)
            self.assertEqual(self.request('GET', url, token=token)[2], b'0123456789')
            self.assertEqual(self.request('HEAD', url, token=token)[0], 200)
            self.assertEqual(self.request('GET', url, token=token, headers={'Range': 'bytes=3-5'})[2], b'345')
            self.assertEqual(self.request('GET', '/files/' + encode(cover.name), token=token)[2], cover.read_bytes())
            self.assertEqual(self.request('GET', '/api/art/' + encode(legacy), token=token)[2], cover.read_bytes())
            self.assertEqual(self.request('GET', '/api/art/prefetch', token=token)[0], 200)
            self.assertEqual(self.request('POST', '/api/art/prefetch', {'paths': [legacy], 'force': True}, token=token)[0], 200)
            self.assertEqual(self.request('POST', '/api/art/prefetch', {'paths': [private]}, token=token)[0], 404)
            self.assertEqual(self.request('POST', '/api/art/prefetch', {'paths': [legacy]}, token=token, headers={'Origin': 'http://evil.example'})[0], 401)
            for path in [private, private.replace('.mp3', '.jpg'), 'unrelated.jpg', 'notes.txt', '.accounts.sqlite3']:
                self.assertEqual(self.request('GET', '/files/' + encode(path), token=token)[0], 404)
            self.assertEqual(self.request('GET', '/api/art/' + encode(private), token=token)[0], 404)
            for path in ['/api/admin', '/api/trash', '/api/statistics', '/api/playlists', '/api/art/refresh', '/api/library/refresh']:
                self.assertEqual(self.request('GET', path, token=token)[0], 401)
            self.assertEqual(self.request('POST', '/api/upload', {}, token=token)[0], 401)
            self.assertEqual(self.request('DELETE', url.replace('/files/', '/api/file/'), token=token)[0], 401)
        self.assertEqual(self.request('GET', '/api/library', token='expired-session')[0], 401)
        self.assertEqual(self.request('GET', '/api/auth/me')[0], 401)
        self.assertEqual(json.loads(self.request('GET', '/api/library', token=self.bob['token'])[2])['files'], [])

    def test_upload_ownership_trash_and_path_aliases(self):
        path = self.private()
        # Multipart upload must always land in the authenticated user's namespace.
        conn = http.client.HTTPConnection(*self.http.server_address)
        body = b'--xx\r\nContent-Disposition: form-data; name="files"; filename="song.mp3"\r\n\r\naudio\r\n--xx--\r\n'
        conn.request('POST', '/api/upload', body, {'Content-Type': 'multipart/form-data; boundary=xx', 'Authorization': 'Bearer ' + self.bob['token']})
        r = conn.getresponse()
        self.assertEqual(r.status, 200)
        uploaded = json.loads(r.read())
        self.assertTrue((server.MUSIC_DIR / 'users' / self.bob['user']['id'] / 'song.mp3').is_file(), uploaded)
        conn.close()
        self.assertEqual(self.request('GET', '/files/users/' + self.bob['user']['id'] + '/../' + self.alice['user']['id'] + '/private.mp3', token=self.bob['token'])[0], 404)
        code, _, raw = self.request('DELETE', '/api/file/' + path, token=self.alice['token'])
        self.assertEqual(code, 200)
        trash = json.loads(raw)['trashId']
        self.assertEqual(json.loads(self.request('GET', '/api/trash', token=self.bob['token'])[2])['files'], [])
        self.assertEqual(self.request('POST', '/api/trash/' + trash + '/restore', {}, self.bob['token'])[0], 404)
        self.assertEqual(self.request('POST', '/api/trash/' + trash + '/restore', {}, self.alice['token'])[0], 200)

    def test_existing_collection_is_admin_private_and_can_be_shared_without_moving(self):
        path = 'трек %.mp3'
        url = '/files/' + server.urllib.parse.quote(path)
        art = '/api/art/' + server.urllib.parse.quote(path)
        self.assertEqual(json.loads(self.request('GET', '/api/library', token=self.bob['token'])[2])['files'], [])
        self.assertEqual(self.request('GET', url, token=self.alice['token'])[2], b'0123456789')
        self.assertEqual(self.request('GET', url, token=self.bob['token'])[0], 404)
        self.assertEqual(self.request('HEAD', url, token=self.bob['token'])[0], 404)
        self.assertEqual(self.request('GET', art, token=self.bob['token'])[0], 404)
        self.assertEqual(self.request('POST', '/api/shares', {'path': path, 'selected': [self.bob['user']['id']]}, self.alice['token'])[0], 200)
        files = json.loads(self.request('GET', '/api/library', token=self.bob['token'])[2])['files']
        self.assertEqual([f['path'] for f in files], [path])
        self.assertEqual(files[0]['access'], 'shared')
        self.assertFalse(files[0]['canManage'])
        self.assertEqual(self.request('GET', url, token=self.bob['token'])[2], b'0123456789')
        self.assertEqual(self.request('DELETE', '/api/file/' + server.urllib.parse.quote(path), token=self.bob['token'])[0], 404)
        self.assertEqual(self.request('POST', '/api/shares', {'path': path, 'selected': []}, self.alice['token'])[0], 200)
        self.assertEqual(self.request('GET', url, token=self.bob['token'])[0], 404)
        self.assertTrue((server.MUSIC_DIR / path).is_file())

    def test_csrf_invalid_registration_and_rate_limit(self):
        self.assertEqual(self.request('POST', '/api/auth/login', {}, headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/auth/register', {'username': '../bad', 'password': 'short'})[0], 400)
        for _ in range(20):
            self.request('POST', '/api/auth/login', {'username': 'alice', 'password': 'wrong'})
        self.assertEqual(self.request('POST', '/api/auth/login', {'username': 'alice', 'password': 'wrong'})[0], 429)


if __name__ == '__main__':
    unittest.main()
