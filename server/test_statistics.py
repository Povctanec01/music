import json
import unittest
import test_accounts
import accounts
import server

class StatisticsTests(unittest.TestCase):
    setUp=test_accounts.AccountsTests.setUp
    tearDown=test_accounts.AccountsTests.tearDown
    request=test_accounts.AccountsTests.request
    register=test_accounts.AccountsTests.register
    private=test_accounts.AccountsTests.private

    def test_statistics_are_private_and_retries_do_not_double_count(self):
        path=self.private()
        body={'id':'session0123456789','path':path,'ms':12000}
        for _ in range(2):self.assertEqual(self.request('POST','/api/listening',body,self.alice['token'])[0],200)
        stats=json.loads(self.request('GET','/api/statistics',token=self.alice['token'])[2])
        self.assertEqual(stats['rows'][0]['ms'],12000);self.assertEqual(stats['rows'][0]['plays'],1)
        self.assertEqual(json.loads(self.request('GET','/api/statistics',token=self.bob['token'])[2])['rows'],[])
        self.assertEqual(self.request('POST','/api/listening',body,self.bob['token'])[0],404)
        self.assertEqual(self.request('POST','/api/listening',{**body,'ms':99999999},self.alice['token'])[0],400)
        self.assertEqual(self.request('GET','/api/admin',token=self.alice['token'])[0],403)
        self.assertEqual(self.request('GET','/api/admin',token=self.bob['token'])[0],403)
        with accounts.database(server.MUSIC_DIR) as db:db.execute("UPDATE users SET username='povstanec' WHERE id=?",(self.alice['user']['id'],))
        code,_,raw=self.request('GET','/api/admin',token=self.alice['token']);self.assertEqual(code,200)
        panel=json.loads(raw);self.assertEqual(panel['rows'][0]['username'],'povstanec');self.assertIn(path,[f['path'] for f in panel['files']])
        self.assertIsNone(panel['files'][0]['uploadedAt'])
        self.assertEqual(self.request('GET','/api/admin')[0],401)

    def test_bulk_sharing_is_atomic_and_owner_only(self):
        path=self.private(); recipients=[self.bob['user']['id']]
        code,_,_=self.request('POST','/api/shares/bulk',{'paths':[path,'трек %.mp3'],'selected':recipients},self.alice['token']);self.assertEqual(code,200)
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],200)
        self.assertEqual(self.request('POST','/api/shares/bulk',{'paths':[path],'selected':[]},self.bob['token'])[0],403)
        self.assertEqual(self.request('POST','/api/shares/bulk',{'paths':[path],'selected':['unknown']},self.alice['token'])[0],400)
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],200)
        self.assertEqual(self.request('POST','/api/shares/bulk',{'paths':[path],'selected':[]},self.alice['token'])[0],200)
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],404)
