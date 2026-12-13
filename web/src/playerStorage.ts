import {readStorage,writeStorage} from './storage.ts'
import type {MusicTrack} from './types'
import type {PlaybackQueue} from './playbackQueue'
export type SavedPlayer={entries:Array<{path:string;playNext:boolean}>;index:number;position:number;playing:boolean;pool:string[]|null}
export function loadAccessFilter(){const value=readStorage('music-web-access');return value==='mine'||value==='shared'?value:'all'}
export function saveAccessFilter(value:string){writeStorage('music-web-access',value)}
export function loadPlayer():SavedPlayer|null{
  try{const s=JSON.parse(readStorage('music-web-player')||'null');if(!s || !Array.isArray(s.entries)||s.entries.length>10000||!Number.isInteger(s.index)||s.index<0||s.index>=s.entries.length||typeof s.position!=='number'||!Number.isFinite(s.position)||s.position<0||typeof s.playing!=='boolean'||s.entries.some((e: {path?:unknown;playNext?:unknown})=>!e||typeof e.path!=='string'||typeof e.playNext!=='boolean')|| !(s.pool===null || Array.isArray(s.pool)&&s.pool.every((p:unknown)=>typeof p==='string')))return null;return s}catch{return null}
}
export function savePlayer(state:SavedPlayer|null){writeStorage('music-web-player',JSON.stringify(state))}
export function restoreQueue(saved:SavedPlayer,tracks:MusicTrack[]):PlaybackQueue|null{
  const byPath=new Map(tracks.map(t=>[t.relativePath,t]));if(!byPath.has(saved.entries[saved.index].path))return null
  const entries=saved.entries.flatMap(e=>{const track=byPath.get(e.path);return track?[{...track,playNext:e.playNext}]:[]})
  const index=saved.entries.slice(0,saved.index).filter(e=>byPath.has(e.path)).length
  return {entries,index}
}

