import {useEffect, type RefObject} from 'react'
import {accountRequest} from './accountApi'
import type {MusicTrack} from './types'
export function useWebListening(audio: RefObject<HTMLAudioElement|null>, track: MusicTrack|null, revision: number) {
  useEffect(()=>{
    const element=audio.current
    if(!element || !track) return
    const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
    let total=0,position=element.currentTime,clock=performance.now(),sent=0
    const send=()=>{ const ms=Math.floor(total); if(ms<=sent) return; void accountRequest('listening',{id,path:track.relativePath,ms}).then(()=>{sent=Math.max(sent,ms)}).catch(()=>{}) }
    const tick=()=>{const now=performance.now(),next=element.currentTime; if(!element.paused && !element.seeking){const delta=(next-position)*1000; if(delta>0 && delta<3000) total+=Math.min(delta,now-clock+100)} position=next;clock=now}
    const timer=window.setInterval(()=>{tick();send()},5000)
    element.addEventListener('timeupdate',tick)
    element.addEventListener('pause',send)
    window.addEventListener('pagehide',send)
    return ()=>{send();clearInterval(timer);element.removeEventListener('timeupdate',tick);element.removeEventListener('pause',send);window.removeEventListener('pagehide',send)}
  },[audio,track,revision])
}
