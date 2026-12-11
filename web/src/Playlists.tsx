import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { accountRequest } from './accountApi'
import type { MusicTrack } from './types'
import './playlists.css'

function trackCount(count: number) {
  const tail = count % 100
  const word = tail >= 11 && tail <= 14 ? 'треков' : count % 10 === 1 ? 'трек' : count % 10 >= 2 && count % 10 <= 4 ? 'трека' : 'треков'
  return `${count} ${word}`
}

type Playlist = { id: string; name: string; paths: string[]; canManage: boolean; ownerName: string; cover: string; selected: string[] }
type Command = { action: 'create' | 'add' | 'remove' | 'delete' | 'rename' | 'reorder' | 'cover' | 'share'; id?: string; name?: string; path?: string; paths?: string[]; color?: string; selected?: string[] }
const PlaylistContext = createContext<{
  playlists: Playlist[]; loading: boolean; error: string; refresh: () => Promise<void>; change: (command: Command) => Promise<void>
} | null>(null)

export function PlaylistProvider({ children }: { children: ReactNode }) {
  const [playlists, setPlaylists] = useState<Playlist[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  async function refresh() {
    setLoading(true)
    try { setPlaylists((await accountRequest('playlists')).playlists); setError('') }
    catch (e) { setError(e instanceof Error ? e.message : 'Не удалось загрузить плейлисты') }
    finally { setLoading(false) }
  }
  async function change(command: Command) {
    const data = await accountRequest('playlists', command)
    setPlaylists(data.playlists)
    setError('')
  }
  useEffect(() => {
    let active = true
    accountRequest('playlists').then(data => { if (active) setPlaylists(data.playlists) })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : 'Не удалось загрузить плейлисты') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])
  return <PlaylistContext.Provider value={{ playlists, loading, error, refresh, change }}>{children}</PlaylistContext.Provider>
}

function usePlaylists() {
  const context = useContext(PlaylistContext)
  if (!context) throw new Error('PlaylistProvider required')
  return context
}

export function PlaylistButton({ track }: { track: MusicTrack }) {
  const { playlists, loading, error, refresh, change } = usePlaylists()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function add(command: Command) {
    setBusy(true); setMessage('')
    try { await change(command); setOpen(false); setName('') }
    catch (e) { setMessage(e instanceof Error ? e.message : 'Не удалось добавить трек') }
    finally { setBusy(false) }
  }
  return <><button type="button" className="play-next-button plain" aria-label={`Добавить в плейлист: ${track.title}`} title="Добавить в плейлист" onClick={() => { setOpen(true); setMessage(''); void refresh() }}>
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h6M16 13v9M11.5 17.5h9" /></svg>
  </button>{open && createPortal(<div className="account-overlay"><section className="share-dialog playlist-dialog" role="dialog" aria-modal="true" aria-label="Добавить в плейлист" onKeyDown={e => { if (e.key === 'Escape' && !busy) setOpen(false) }}>
    <h2>Добавить в плейлист</h2><p className="playlist-track-name">{track.title}</p>
    {loading ? <p role="status">Загружаю плейлисты…</p> : error ? <p role="alert">{error}</p> : playlists.some(p => p.canManage) ? <div className="playlist-choices">{playlists.filter(p => p.canManage).map(playlist => <button className="btn" key={playlist.id} disabled={busy || playlist.paths.includes(track.relativePath)} onClick={() => void add({ action: 'add', id: playlist.id, path: track.relativePath })}>
      <span>{playlist.name}</span><small>{playlist.paths.includes(track.relativePath) ? 'Уже добавлен' : trackCount(playlist.paths.length)}</small>
    </button>)}</div> : <p>Плейлистов пока нет. Создайте первый — трек сразу попадёт в него.</p>}
    <form className="playlist-create" onSubmit={e => { e.preventDefault(); if (name.trim()) void add({ action: 'create', name: name.trim(), path: track.relativePath }) }}>
      <label>Новый плейлист<input autoFocus required maxLength={80} value={name} onChange={e => setName(e.target.value)} placeholder="Название плейлиста" /></label>
      <button className="btn btn-primary" disabled={busy || loading || !name.trim()}>{busy ? 'Добавляю…' : 'Создать и добавить'}</button>
    </form>
    {message && <p role="alert">{message}</p>}<button type="button" className="btn" disabled={busy} onClick={() => setOpen(false)}>Закрыть</button>
  </section></div>, document.body)}</>
}

export function PlaylistsPage({ tracks, onPlay, renderTrack }: { tracks: MusicTrack[]; onPlay: (track: MusicTrack, tracks: MusicTrack[]) => void; renderTrack: (track: MusicTrack, tracks: MusicTrack[]) => ReactNode }) {
  const { playlists, loading, error, refresh, change } = usePlaylists()
  const [selected, setSelected] = useState<string | null>(null)
  const [dragged, setDragged] = useState<number | null>(null)
  const [rename, setRename] = useState('')
  const [shareUsers, setShareUsers] = useState<Array<{id: string; username: string}>>([])
  const [sharing, setSharing] = useState(false)
  const [recipients, setRecipients] = useState<string[]>([])
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const current = playlists.find(p => p.id === selected)
  const byPath = new Map(tracks.map(track => [track.relativePath, track]))
  const available = (playlist: Playlist) => playlist.paths.flatMap(path => byPath.has(path) ? [byPath.get(path)!] : [])
  async function mutate(command: Command) {
    setBusy(true); setMessage('')
    try { await change(command); setName('') }
    catch (e) { setMessage(e instanceof Error ? e.message : 'Не удалось сохранить плейлист') }
    finally { setBusy(false) }
  }
  return <section className="page-grid playlists-page">
    <article className="panel"><div className="section-heading"><h2>Мои плейлисты</h2><button className="btn" disabled={loading || busy} onClick={() => void refresh()}>Обновить плейлисты</button></div><p className="subtitle">Ваши списки хранятся в аккаунте. Добавляйте треки кнопкой «Добавить в плейлист» в библиотеке.</p>
      <form className="playlist-create" onSubmit={e => { e.preventDefault(); if (name.trim()) void mutate({ action: 'create', name: name.trim() }) }}>
        <label>Название<input required maxLength={80} value={name} onChange={e => setName(e.target.value)} placeholder="Новый плейлист" /></label><button className="btn btn-primary" disabled={busy || loading || !name.trim()}>Создать плейлист</button>
      </form>
      {message && <p role="alert">{message}</p>}{error && <p role="alert">{error}<button className="btn" onClick={() => void refresh()}>Повторить</button></p>}
      {loading ? <p>Загружаю…</p> : !playlists.length ? <p>Плейлистов пока нет.</p> : <div className="playlist-grid">{playlists.map(playlist => <button className="playlist-tile" type="button" key={playlist.id} aria-pressed={selected === playlist.id} onClick={() => { setSelected(playlist.id); setRename(playlist.name); setSharing(false) }}><span className={`playlist-cover cover-${playlist.cover}`} aria-hidden="true">♫</span><strong>{playlist.name}</strong><span>{trackCount(available(playlist).length)}{!playlist.canManage && ` • От ${playlist.ownerName}`}</span></button>)}</div>}
    </article>
    {current && <article className="panel"><div className="section-heading"><h2>{current.name}</h2><div className="actions"><button className="btn btn-primary" disabled={!available(current).length} onClick={() => onPlay(available(current)[0], available(current))}>▶ Воспроизвести</button><button className="btn" hidden={!current.canManage} disabled={busy} onClick={() => { if (window.confirm(`Удалить плейлист «${current.name}»? Музыкальные файлы останутся в библиотеке.`)) void mutate({ action: 'delete', id: current.id }) }}>Удалить плейлист</button></div></div>
      {current.canManage && <>
        <form className="playlist-create" onSubmit={e => { e.preventDefault(); void mutate({action: 'rename', id: current.id, name: rename}) }}><label>Название плейлиста<input value={rename} maxLength={80} required onChange={e => setRename(e.target.value)} /></label><button className="btn" disabled={busy || !rename.trim()}>Переименовать</button></form>
        <div className="actions" aria-label="Обложка плейлиста">{['blue','purple','green','orange','pink','slate'].map(color => <button key={color} type="button" className={`playlist-cover cover-${color}`} aria-label={`Обложка ${color}`} aria-pressed={current.cover === color} disabled={busy} onClick={() => void mutate({action: 'cover', id: current.id, color})}>♫</button>)}
          <button className="btn" disabled={busy} onClick={async () => { try { const result = await accountRequest('playlist-users'); setShareUsers(result.users); setRecipients(current.selected); setSharing(true) } catch (e) { setMessage(String(e)) } }}>Поделиться плейлистом</button></div>
        {sharing && <div className="playlist-sharing"><p>Получатели увидят плейлист и ваши треки в нём. Для чужих треков нужен отдельный доступ от владельца. Снятие отметки отзывает доступ через плейлист.</p>{shareUsers.map(user => <label key={user.id}><input type="checkbox" checked={recipients.includes(user.id)} onChange={e => setRecipients(e.target.checked ? [...recipients,user.id] : recipients.filter(id => id !== user.id))} />{user.username}</label>)}{!shareUsers.length && <p>Других пользователей пока нет.</p>}<button className="btn" disabled={busy} onClick={async () => { await mutate({action:'share', id:current.id, selected:recipients}); }}>Сохранить доступ</button><button className="btn" onClick={() => setSharing(false)}>Закрыть</button></div>}
      </>}
      {!available(current).length ? <p className="subtitle">Плейлист пуст. Добавьте доступные вам треки из библиотеки.</p> : available(current).map((track, index, list) => <div className="playlist-track" key={track.id} draggable={current.canManage && !busy} onDragStart={() => setDragged(index)} onDragEnd={() => setDragged(null)} onDragOver={e => { if (current.canManage) e.preventDefault() }} onDrop={e => { e.preventDefault(); if (!current.canManage || dragged === null || dragged === index) return; const paths = [...current.paths]; paths.splice(index, 0, paths.splice(dragged, 1)[0]); setDragged(null); void mutate({action:'reorder', id:current.id, paths}) }}>
        {renderTrack(track, list)}{current.canManage && <div className="actions"><button className="btn" disabled={busy || index === 0} aria-label={`Поднять: ${track.title}`} onClick={() => { const paths=[...current.paths]; [paths[index-1],paths[index]]=[paths[index],paths[index-1]]; void mutate({action:'reorder', id:current.id, paths}) }}>↑</button><button className="btn" disabled={busy || index === list.length-1} aria-label={`Опустить: ${track.title}`} onClick={() => { const paths=[...current.paths]; [paths[index+1],paths[index]]=[paths[index],paths[index+1]]; void mutate({action:'reorder', id:current.id, paths}) }}>↓</button><button type="button" className="btn" disabled={busy} aria-label={`Убрать из плейлиста: ${track.title}`} onClick={() => void mutate({ action: 'remove', id: current.id, path: track.relativePath })}>Убрать</button></div>}
      </div>)}
    </article>}
  </section>
}
