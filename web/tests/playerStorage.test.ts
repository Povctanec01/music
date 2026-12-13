import {test} from 'node:test'
import assert from 'node:assert/strict'
import {setStorageUser,writeStorage} from '../src/storage.ts'
import {loadAccessFilter,saveAccessFilter,loadPlayer,savePlayer,restoreQueue,type SavedPlayer} from '../src/playerStorage.ts'
import type {MusicTrack} from '../src/types.ts'
test('player and library selection survive reload and remain isolated by account',()=>{
 const values=new Map<string,string>();Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>values.set(k,v)}})
 setStorageUser('alice');saveAccessFilter('shared')
 const saved:SavedPlayer={entries:[{path:'gone',playNext:false},{path:'a',playNext:false},{path:'a',playNext:true},{path:'b',playNext:false}],index:2,position:47.25,playing:false,pool:['a','b']}
 savePlayer(saved);assert.equal(loadAccessFilter(),'shared');assert.deepEqual(loadPlayer(),saved)
 const tracks=['a','b'].map(path=>({id:'fresh:'+path,relativePath:path,remoteUrl:'new-server/'+path} as MusicTrack))
 const restored=restoreQueue(loadPlayer()!,tracks)!
 assert.equal(restored.index,1);assert.equal(restored.entries[1].playNext,true);assert.equal(restored.entries[1].remoteUrl,'new-server/a')
 assert.equal(restoreQueue(saved,[tracks[1]]),null)
 setStorageUser('bob');assert.equal(loadAccessFilter(),'all');assert.equal(loadPlayer(),null)
 setStorageUser('alice');assert.equal(loadPlayer()!.position,47.25)
 for(const malformed of ['{','null',JSON.stringify({...saved,position:-1}),JSON.stringify({...saved,index:99}),JSON.stringify({...saved,pool:1}),JSON.stringify({...saved,entries:[null]})]){writeStorage('music-web-player',malformed);assert.equal(loadPlayer(),null)}
 setStorageUser('')
})
