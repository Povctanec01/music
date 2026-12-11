import json
import unittest
import http.client
import test_accounts
import server

class ExtendedFeaturesTests(unittest.TestCase):
    setUp = test_accounts.AccountsTests.setUp
    tearDown = test_accounts.AccountsTests.tearDown
    request = test_accounts.AccountsTests.request
    register = test_accounts.AccountsTests.register
    private = test_accounts.AccountsTests.private

    def command(self,user,**body):
        code,_,raw=self.request('POST','/api/playlists',body,user['token'])
        return code,json.loads(raw)

    def test_share_playlist_reorder_cover_and_revoke_without_resharing_foreign_tracks(self):
        path=self.private()
        _,data=self.command(self.alice,action='create',name='Shared',path=path)
        identifier=data['playlists'][0]['id']
        self.command(self.alice,action='add',id=identifier,path='трек %.mp3')
        code,data=self.command(self.alice,action='reorder',id=identifier,paths=['трек %.mp3',path])
        self.assertEqual(code,200);self.assertEqual(data['playlists'][0]['paths'],['трек %.mp3',path])
        self.assertEqual(self.command(self.alice,action='reorder',id=identifier,paths=[path,path])[0],400)
        self.assertEqual(self.command(self.alice,action='cover',id=identifier,color='purple')[0],200)
        self.assertEqual(self.command(self.alice,action='cover',id=identifier,color='<script>')[0],400)
        self.assertEqual(self.command(self.alice,action='cover',id=identifier,color=[])[0],400)
        self.command(self.alice,action='share',id=identifier,selected=[self.bob['user']['id']])
        code,_,raw=self.request('GET','/api/playlists',token=self.bob['token'])
        playlist=json.loads(raw)['playlists'][0];self.assertFalse(playlist['canManage']);self.assertEqual(playlist['cover'],'purple');self.assertEqual(playlist['paths'],['трек %.mp3',path])
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],200)
        self.assertEqual(self.command(self.bob,action='rename',id=identifier,name='Stolen')[0],404)
        charlie=self.register('charlie')
        _,data=self.command(self.bob,action='create',name='Forwarded',path=path)
        forwarded=data['playlists'][0]['id'] if data['playlists'][0]['canManage'] else data['playlists'][1]['id']
        self.assertEqual(self.command(self.bob,action='share',id=forwarded,selected=[charlie['user']['id']])[0],200)
        self.assertEqual(self.request('GET','/files/'+path,token=charlie['token'])[0],404)
        # Independent direct share survives withdrawing playlist access.
        self.request('POST','/api/shares',{'path':path,'selected':[self.bob['user']['id']]},self.alice['token'])
        self.command(self.alice,action='share',id=identifier,selected=[])
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],200)
        self.assertEqual(self.request('GET','/files/%D1%82%D1%80%D0%B5%D0%BA%20%25.mp3',token=self.bob['token'])[0],404)
        self.request('POST','/api/shares',{'path':path,'selected':[]},self.alice['token'])
        self.assertEqual(self.request('GET','/files/'+path,token=self.bob['token'])[0],404)

    def test_password_change_admin_reset_and_all_session_revocation(self):
        endpoint='/api/auth/settings'
        self.assertEqual(self.request('GET',endpoint)[0],401)
        self.assertEqual(self.request('POST',endpoint,{'action':[]},self.alice['token'])[0],400)
        self.assertEqual(json.loads(self.request('GET',endpoint,token=self.bob['token'])[2])['users'],[])
        self.assertEqual(self.request('POST',endpoint,{'action':'reset_password','userId':self.alice['user']['id'],'password':'replacement-123','currentPassword':'test-password-123'},self.bob['token'])[0],403)
        body={'action':'password','currentPassword':'wrong','password':'replacement-123'}
        self.assertEqual(self.request('POST',endpoint,body,self.bob['token'])[0],403)
        body['currentPassword']='test-password-123'
        self.assertEqual(self.request('POST',endpoint,body,self.bob['token'])[0],200)
        self.assertEqual(self.request('GET','/api/library',token=self.bob['token'])[0],401)
        code,_,raw=self.request('POST','/api/auth/login',{'username':'bob','password':'replacement-123'});self.assertEqual(code,200);token=json.loads(raw)['token']
        body={'action':'reset_password','userId':self.bob['user']['id'],'currentPassword':'test-password-123','password':'reset-password-123'}
        self.assertEqual(self.request('POST',endpoint,body,self.alice['token'])[0],200)
        self.assertEqual(self.request('GET','/api/library',token=token)[0],401)
        self.assertEqual(self.request('POST',endpoint,{'action':'logout_all'},self.alice['token'])[0],200)
        self.assertEqual(self.request('GET','/api/library',token=self.alice['token'])[0],401)

    def upload(self,filename,content,mode='safe'):
        body=b'--xx\r\nContent-Disposition: form-data; name="files"; filename="'+filename.encode()+b'"\r\n\r\n'+content+b'\r\n--xx--\r\n'
        connection=http.client.HTTPConnection(*self.http.server_address,timeout=5)
        connection.request('POST','/api/upload?conflict='+mode,body,{'Content-Type':'multipart/form-data; boundary=xx','Authorization':'Bearer '+self.bob['token']})
        response=connection.getresponse(); result=response.status,json.loads(response.read());connection.close();return result

    def test_upload_safe_collision_duplicate_rename_and_explicit_replacement(self):
        self.assertEqual(self.upload('song.mp3',b'one')[0],200)
        self.assertTrue(self.upload('copy.mp3',b'one')[1]['uploaded'][0]['skipped'])
        self.assertEqual(self.upload('song.mp3',b'two')[0],409)
        root=server.MUSIC_DIR/'users'/self.bob['user']['id']
        self.assertEqual((root/'song.mp3').read_bytes(),b'one')
        self.assertTrue(self.upload('song.mp3',b'two','rename')[1]['uploaded'][0]['path'].endswith('song (2).mp3'))
        self.assertEqual(self.upload('song.mp3',b'new','replace')[0],200)
        self.assertEqual((root/'song.mp3').read_bytes(),b'new')
        self.assertEqual(list(root.glob('.upload-*')),[])
