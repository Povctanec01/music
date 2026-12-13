import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { accountRequest } from './accountApi'

export function StatsLinks() {
  const [admin,setAdmin]=useState(false)
  useEffect(()=>{accountRequest('auth/me').then(d=>setAdmin(d.user?.admin && d.user.username.toLowerCase()==='povstanec')).catch(()=>{})},[])
  return <><NavLink className="nav-item" to="/statistics">📊 Статистика</NavLink>{admin && <NavLink className="nav-item" to="/admin">⚙ Админ-панель</NavLink>}</>
}


type Row={username:string;user_id:string;path:string;ms:number;plays:number;lastPlayed:number}
type FileRow={path:string;title?:string;ownerName:string;uploadedAt:number|null;uploadedBy:string}
type Data={rows:Row[];users:Array<{id:string;username:string}>;files?:FileRow[];since:string}
const time=(ms:number)=>`${Math.floor(ms/3600000)} ч ${Math.floor(ms/60000)%60} мин ${Math.floor(ms/1000)%60} с`
const date=(ms:number|null)=>ms ? new Date(ms).toLocaleString('ru-RU') : 'Неизвестно (до включения учёта)'
export function StatisticsPage({admin=false}:{admin?:boolean}) {
  const [data,setData]=useState<Data|null>(null),[error,setError]=useState(''),[query,setQuery]=useState(''),[user,setUser]=useState('')
  async function refresh(){try{setData(await accountRequest(admin?'admin':'statistics'));setError('')}catch(e){setError(String(e))}}
  useEffect(()=>{let active=true; accountRequest(admin?'admin':'statistics').then(d=>{if(active){setData(d);setError('')}}).catch(e=>{if(active)setError(String(e))});return ()=>{active=false}},[admin])
  const rows=data?.rows.filter(r=>!user || r.user_id===user) || []
  return <section className="page-grid stats-page"><article className="panel"><div className="section-heading"><h2>{admin?'Админ-панель':'Моя статистика'}</h2><button className="btn" onClick={()=>void refresh()}>Обновить статистику</button></div>{error && <p role="alert">{error}</p>}{!data && !error && <p>Загрузка…</p>}{data && <><p>{data.since}</p>{admin && <label className="field">Пользователь<select value={user} onChange={e=>setUser(e.target.value)}><option value="">Все пользователи</option>{data.users.map(u=><option key={u.id} value={u.id}>{u.username}</option>)}</select></label>}<p><strong>{time(rows.reduce((sum,r)=>sum+r.ms,0))}</strong> прослушано · {rows.reduce((sum,r)=>sum+r.plays,0)} прослушиваний</p>{admin && <div className="stats-scroll"><table><caption>По пользователям</caption><thead><tr><th>Пользователь</th><th>Время</th><th>Прослушивания</th></tr></thead><tbody>{data.users.filter(u=>!user || u.id===user).map(u=>{const list=rows.filter(r=>r.user_id===u.id);return <tr key={u.id}><td>{u.username}</td><td>{time(list.reduce((s,r)=>s+r.ms,0))}</td><td>{list.reduce((s,r)=>s+r.plays,0)}</td></tr>})}</tbody></table></div>}<div className="stats-scroll"><table><caption>Прослушанные треки</caption><thead><tr>{admin && <th>Пользователь</th>}<th>Трек</th><th>Время</th><th>Прослушивания</th><th>Последнее</th></tr></thead><tbody>{rows.map(r=><tr key={r.user_id+r.path}>{admin && <td>{r.username}</td>}<td>{r.path}</td><td>{time(r.ms)}</td><td>{r.plays}</td><td>{date(r.lastPlayed)}</td></tr>)}</tbody></table>{!rows.length && <p>Прослушиваний пока нет.</p>}</div></>}</article>{admin && data?.files && <article className="panel"><h2>Вся музыка ({data.files.length})</h2><p>Для старых файлов точное время загрузки неизвестно. Новые загрузки через сайт и приложение фиксируются с пользователем и датой; файлы, добавленные через WinSCP, не имеют записи о загрузке.</p><input aria-label="Поиск по всей музыке" placeholder="Название, путь или владелец" value={query} onChange={e=>setQuery(e.target.value)} /><div className="stats-scroll"><table><thead><tr><th>Трек</th><th>Владелец</th><th>Кто загрузил</th><th>Когда загрузил</th></tr></thead><tbody>{data.files.filter(f=>`${f.title} ${f.path} ${f.ownerName}`.toLowerCase().includes(query.toLowerCase())).map(f=><tr key={f.path}><td>{f.title || f.path}<small>{f.path}</small></td><td>{f.ownerName}</td><td>{f.uploadedBy}</td><td>{date(f.uploadedAt)}</td></tr>)}</tbody></table></div></article>}</section>
}
