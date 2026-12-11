import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

type Settings = { user: {id: string; admin: boolean}; sessions: number; users: Array<{id: string; username: string; admin: boolean}> }
export function AccountSettings() {
  const [data, setData] = useState<Settings | null>(null)
  const [current, setCurrent] = useState('')
  const [password, setPassword] = useState('')
  const [target, setTarget] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  useEffect(() => { accountRequest('auth/settings').then(setData).catch(e => setMessage(String(e))) }, [])
  async function submit(action: string) {
    setBusy(true); setMessage('')
    try { await accountRequest('auth/settings', {action, currentPassword:current, password, userId:target}); setPassword(''); setCurrent(''); if (action !== 'reset_password' || target === data?.user.id) window.dispatchEvent(new Event('music-session-expired')); else setMessage('Пароль изменён, все сеансы пользователя завершены. Передайте новый пароль пользователю лично.') }
    catch(e) { setMessage(e instanceof Error ? e.message : 'Не удалось сохранить') }
    finally { setBusy(false) }
  }
  return <article className="panel"><h2>Безопасность аккаунта</h2><p>Активных сеансов: {data?.sessions ?? '…'}. После смены пароля потребуется войти заново на всех устройствах.</p>
    <form className="playlist-create" onSubmit={e => { e.preventDefault(); void submit(target ? 'reset_password' : 'password') }}>
      {data?.user.admin && <label>Для кого изменить пароль<select value={target} onChange={e => setTarget(e.target.value)}><option value="">Мой аккаунт</option>{data.users.filter(u => u.id !== data.user.id).map(u => <option key={u.id} value={u.id}>{u.username}{u.admin ? ' (администратор)' : ''}</option>)}</select></label>}
      <label>Ваш текущий пароль<input required type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} /></label><label>Новый пароль<input required minLength={8} type="password" autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} /></label><button className="btn" disabled={busy || !data}>Изменить пароль</button>
    </form><button className="btn" disabled={busy || !data} onClick={() => { if (window.confirm('Завершить все сеансы, включая этот?')) void submit('logout_all') }}>Выйти на всех устройствах</button>{message && <p role="status">{message}</p>}
  </article>
}
