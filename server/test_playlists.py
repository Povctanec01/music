import json
import unittest
import test_accounts


class PlaylistTests(unittest.TestCase):
    setUp = test_accounts.AccountsTests.setUp
    tearDown = test_accounts.AccountsTests.tearDown
    request = test_accounts.AccountsTests.request
    register = test_accounts.AccountsTests.register
    private = test_accounts.AccountsTests.private

    def command(self, user, **body):
        code, _, raw = self.request('POST', '/api/playlists', body, user['token'])
        return code, json.loads(raw)

    def lists(self, user):
        code, _, raw = self.request('GET', '/api/playlists', token=user['token'])
        self.assertEqual(code, 200)
        return json.loads(raw)['playlists']

    def test_create_add_order_remove_delete_and_account_isolation(self):
        self.assertEqual(self.lists(self.alice), [])
        self.assertEqual(self.lists(self.bob), [])
        code, data = self.command(self.alice, action='create', name=' Избранная подборка ', path='трек %.mp3')
        self.assertEqual(code, 200)
        playlist = data['playlists'][0]
        self.assertEqual(playlist['name'], 'Избранная подборка')
        self.assertEqual(playlist['paths'], ['трек %.mp3'])
        identifier = playlist['id']
        self.assertEqual(self.lists(self.bob), [])
        for action in ['add', 'remove', 'delete', 'rename']:
            self.assertEqual(self.command(self.bob, action=action, id=identifier, name='Stolen', path='missing.mp3')[0], 404)
        path = self.private()
        self.assertEqual(self.command(self.alice, action='add', id=identifier, path=path)[0], 200)
        self.assertEqual(self.command(self.alice, action='add', id=identifier, path=path)[0], 200)
        self.assertEqual(self.lists(self.alice)[0]['paths'], ['трек %.mp3', path])
        self.assertEqual(self.command(self.alice, action='remove', id=identifier, path='трек %.mp3')[0], 200)
        self.assertEqual(self.lists(self.alice)[0]['paths'], [path])
        self.assertEqual(self.command(self.alice, action='rename', id=identifier, name='Новое название')[0], 200)
        self.assertEqual(self.lists(self.alice)[0]['name'], 'Новое название')
        self.assertEqual(self.command(self.alice, action='delete', id=identifier)[0], 200)
        self.assertEqual(self.lists(self.alice), [])

    def test_membership_never_grants_media_access_and_revocation_hides_paths(self):
        path = self.private()
        self.assertEqual(self.command(self.bob, action='create', name='Secret', path=path)[0], 404)
        self.assertEqual(self.lists(self.bob), [])
        self.assertEqual(self.request('POST', '/api/shares', {'path': path, 'selected': [self.bob['user']['id']]}, self.alice['token'])[0], 200)
        code, data = self.command(self.bob, action='create', name='Доступное', path=path)
        self.assertEqual(code, 200)
        self.assertEqual(data['playlists'][0]['paths'], [path])
        self.assertEqual(self.request('POST', '/api/shares', {'path': path, 'selected': []}, self.alice['token'])[0], 200)
        self.assertEqual(self.lists(self.bob)[0]['paths'], [])
        self.assertEqual(self.request('GET', '/files/' + path, token=self.bob['token'])[0], 404)

    def test_invalid_requests_are_rejected_without_creating_playlists(self):
        for body in [{'action': 'create', 'name': ''}, {'action': 'create', 'name': 'x' * 81}, {'action': [], 'name': 'x'}, {'action': 'create', 'name': 'x', 'path': []}]:
            self.assertEqual(self.command(self.alice, **body)[0], 400)
        self.assertEqual(self.lists(self.alice), [])
        self.assertEqual(self.request('GET', '/api/playlists')[0], 401)
