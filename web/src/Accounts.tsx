import { accountRequest } from './accountApi'
import { createPortal } from 'react-dom'
import { useEffect, useState, type ReactNode } from 'react'
import { setStorageUser } from './storage'
import type { MusicTrack } from './types'
import './accounts.css'

type User = { id: string; username: string; admin: boolean }

export function AccountGate({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [register, setRegister] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  function accept(next: User | null, broadcast = false) {
    setStorageUser(next?.id ?? ''); setUser(next)
    if (broadcast) { try { localStorage.setItem('music-account-change', String(Date.now())) } catch { /* storage disabled */ } }
  }
  useEffect(() => {
    let active = true
    accountRequest('auth/me').then(data => { if (active) accept(data.user) }).catch(() => {}).finally(() => { if (active) setLoading(false) })
    const expired = () => accept(null)
    const changed = (event: StorageEvent) => {
      if (event.key === 'music-account-change') accountRequest('auth/me').then(data => { if (active) accept(data.user) }).catch(() => { if (active) accept(null) })
    }
    window.addEventListener('music-session-expired', expired)
    window.addEventListener('storage', changed)
    return () => { active = false; window.removeEventListener('music-session-expired', expired); window.removeEventListener('storage', changed) }
  }, [])
  if (loading) return <main className="account-page">Подключаюсь к серверу…</main>
  if (!user) return <main className="account-page"><form className="account-form" onSubmit={async event => {
    event.preventDefault(); setBusy(true); setError('')
    try { const data = await accountRequest(register ? 'auth/register' : 'auth/login', { username, password }); accept(data.user, true); setPassword('') }
    catch (e) { setError(e instanceof Error ? e.message : 'Ошибка входа') }
    finally { setBusy(false) }
  }}>
    <h1>Music</h1><h2>{register ? 'Создать аккаунт' : 'Войти в библиотеку'}</h2>
    <p>Ваша музыка и треки, которыми с вами поделились.</p>
    <label>Логин<input required autoComplete="username" value={username} maxLength={32} onChange={e => setUsername(e.target.value)} /></label>
    <label>Пароль<input required type="password" autoComplete={register ? 'new-password' : 'current-password'} minLength={register ? 8 : 1} value={password} onChange={e => setPassword(e.target.value)} /></label>
    {register && <small>Логин: 3–32 латинских буквы, цифры, _ или -. Пароль: от 8 символов.</small>}
    {error && <p role="alert">{error}</p>}
    <button className="btn" disabled={busy}>{busy ? 'Подождите…' : register ? 'Зарегистрироваться' : 'Войти'}</button>
    <button className="btn account-switch" type="button" disabled={busy} onClick={() => { setRegister(!register); setError('') }}>{register ? 'Уже есть аккаунт? Войти' : 'Создать аккаунт'}</button>
  </form></main>
  return <div className="account-shell" key={user.id}><div className="account-bar"><span>{user.username}</span><button type="button" onClick={async () => {
    try { await accountRequest('auth/logout', {}); accept(null, true) } catch (e) { setError(String(e)) }
  }}>Выйти</button>{error && <span role="alert">{error}</span>}</div>{children}</div>
}

export function ShareButton({ track }: { track: MusicTrack }) {
  const [open, setOpen] = useState(false)
  const [tracks, setTracks] = useState<Array<{path:string;title?:string}>>([])
  const [paths, setPaths] = useState<string[]>([])
  const [done, setDone] = useState(false)
  const [users, setUsers] = useState<Array<{ id: string; username: string }>>([])
  const [selected, setSelected] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (track.access !== 'mine') return null
  return <><button type="button" className="play-next-button plain" aria-label={`Поделиться: ${track.title}`} title="Поделиться" onClick={async () => {
    setOpen(true); setBusy(true); setError(''); setDone(false); setPaths([track.relativePath]); setTracks([])
    try { const data = await accountRequest(`shares?path=${encodeURIComponent(track.relativePath)}`); setUsers(data.users); setSelected(data.selected); const library=await accountRequest('library'); setTracks(library.files.filter((f: {canManage:boolean}) => f.canManage)) }
    catch (e) { setError(String(e)) } finally { setBusy(false) }
  }}>↗</button>
    {open && createPortal(<div className="account-overlay"><section className="share-dialog" role="dialog" aria-modal="true" aria-label="Доступ к треку">
      <h2>Поделиться музыкой</h2><p>Выберите треки. Сохранение заменяет список получателей у выбранных треков.</p>
      <button className="btn" disabled={busy} onClick={() => setPaths(paths.length === tracks.length ? [] : tracks.map(t=>t.path))}>{paths.length === tracks.length && tracks.length ? 'Снять выбор треков' : 'Выбрать всё'}</button>
      <div className="share-users share-tracks">{tracks.map(t=><label key={t.path}><input type="checkbox" disabled={busy} checked={paths.includes(t.path)} onChange={e=>setPaths(e.target.checked ? [...paths,t.path] : paths.filter(p=>p!==t.path))} /><span>{t.title || t.path}</span></label>)}</div><p>Выбрано: {paths.length}. Получатели:</p><p>Кто сможет слушать и скачивать этот трек? Снимите отметку, чтобы отозвать доступ.</p>
      {!users.length && !busy && <p>Других пользователей пока нет.</p>}
      <div className="share-users">{users.map(user => <label key={user.id}><input type="checkbox" disabled={busy} checked={selected.includes(user.id)} onChange={e => setSelected(e.target.checked ? [...selected, user.id] : selected.filter(id => id !== user.id))} />{user.username}</label>)}</div>
      {error && <p role="alert">{error}</p>}{done && <p role="status">Доступ сохранён</p>}
      <button className="btn" disabled={busy || !paths.length} onClick={async () => {
        setBusy(true); setError('')
        try { await accountRequest('shares/bulk', { paths, selected }); setDone(true) }
        catch (e) { setError(String(e)) } finally { setBusy(false) }
      }}>Сохранить доступ</button><button type="button" className="btn" onClick={() => setOpen(false)}>Закрыть</button>
    </section></div>, document.body)}
  </>
}
