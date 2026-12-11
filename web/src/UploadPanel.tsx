import { useEffect, useRef, useState } from 'react'
import { sha256Blob } from './sha256'

type Job = {file: File; folder: string; progress: number; state: 'waiting'|'uploading'|'done'|'error'; message: string}
function sendFile(base: string, job: Job, conflict: string, progress: (value: number) => void, signal: AbortSignal) {
  return new Promise<{skipped: boolean}>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const abort = () => xhr.abort()
    signal.addEventListener('abort', abort, {once:true})
    const clean = () => signal.removeEventListener('abort', abort)
    xhr.open('POST', `${base.replace(/\/$/,'')}/api/upload?path=${encodeURIComponent(job.folder)}&conflict=${conflict}`)
    xhr.withCredentials = true
    xhr.upload.onprogress = e => { if (e.lengthComputable) progress(Math.min(99, Math.round(100*e.loaded/e.total))) }
    xhr.onerror = () => { clean(); reject(new Error('Нет соединения. Проверьте сеть и повторите загрузку.')) }
    xhr.onabort = () => { clean(); reject(new Error('Загрузка отменена')) }
    xhr.onload = () => { clean(); let data; try { data = JSON.parse(xhr.responseText) } catch { reject(new Error(`Ответ сервера: ${xhr.status}`)); return }
      if (xhr.status === 401) window.dispatchEvent(new Event('music-session-expired'))
      if (xhr.status < 200 || xhr.status >= 300) reject(new Error(data.error || `Ошибка ${xhr.status}`)); else resolve({skipped:!!data.uploaded?.[0]?.skipped})
    }
    void sha256Blob(job.file).then(hash => { if (signal.aborted) { clean(); reject(new Error('Загрузка отменена')); return } xhr.setRequestHeader('X-File-Size',String(job.file.size)); xhr.setRequestHeader('X-Content-SHA256',hash); const form=new FormData(); form.append('files',job.file,job.file.name); xhr.send(form) }).catch(e => { clean(); reject(e) })
  })
}

export function UploadPanel({base, folder, onComplete}: {base: string; folder: string; onComplete: () => Promise<void>}) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [busy, setBusy] = useState(false)
  const [conflict, setConflict] = useState('safe')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  function choose(files: FileList | null) {
    if (!files || busy) return
    setJobs([...files].map(file => { const path = file.webkitRelativePath.split('/').slice(0,-1).join('/'); const valid = /\.(mp3|flac|ogg|opus|m4a|aac|wav)$/i.test(file.name); return {file,folder:[folder,path].filter(Boolean).join('/'),progress:0,state:valid ? 'waiting' : 'error',message:valid ? '' : 'Формат не поддерживается: выберите аудиофайл'} }))
  }
  async function run() {
    if (busy) return
    setBusy(true); const abort = new AbortController(); controller.current=abort
    try { for (let index=0; index<jobs.length; index++) { const job=jobs[index]; if (job.state==='done' || !/\.(mp3|flac|ogg|opus|m4a|aac|wav)$/i.test(job.file.name) || abort.signal.aborted) continue
      const update = (patch: Partial<Job>) => setJobs(previous => previous.map((j,i) => i===index ? {...j,...patch} : j))
      update({state:'uploading',progress:0,message:'Подготовка и проверка файла…'})
      try { const result=await sendFile(base,job,conflict,value=>update({progress:value,message:value<99 ? 'Загрузка…' : 'Проверка на сервере…'}),abort.signal); update({state:'done',progress:100,message:result.skipped ? 'Уже есть в вашей библиотеке — пропущен' : 'Загружен'}) }
      catch(e) { update({state:'error',message:e instanceof Error ? e.message : 'Ошибка загрузки'}) }
    } await onComplete() } finally {setBusy(false);controller.current=null}
  }
  return <div className="upload-panel"><div className="actions"><label className="btn">Выбрать файлы<input type="file" accept=".mp3,.flac,.ogg,.opus,.m4a,.aac,.wav" multiple hidden disabled={busy} onChange={e=>{ choose(e.target.files);e.target.value='' }} /></label><label className="btn">Выбрать папку<input type="file" multiple hidden disabled={busy} ref={node=>{if(node) node.setAttribute('webkitdirectory','')}} onChange={e=>{ choose(e.target.files);e.target.value='' }} /></label></div>
    <label className="field">Если имя файла уже занято<select value={conflict} disabled={busy} onChange={e=>setConflict(e.target.value)}><option value="safe">Сообщить об ошибке, сохранить существующий</option><option value="rename">Сохранить с новым именем</option><option value="replace">Заменить существующий файл</option></select></label><p className="subtitle">Структура выбранной папки сохраняется. Одинаковые файлы пропускаются при безопасной загрузке и переименовании. Замена выполняется только после проверки целостности.</p>
    {!!jobs.length && <><div className="actions"><button className="btn btn-primary" disabled={busy || jobs.every(j=>j.state==='done')} onClick={()=>void run()}>{jobs.some(j=>j.state==='error') ? 'Повторить незагруженные' : 'Загрузить'}</button>{busy && <button className="btn" onClick={()=>controller.current?.abort()}>Остановить</button>}</div><ul className="upload-jobs">{jobs.map((job,index)=><li key={index}><strong>{job.file.webkitRelativePath || job.file.name}</strong><progress max={100} value={job.progress} aria-label={`Загрузка ${job.file.name}`} /><span role="status">{job.message || 'Ожидает загрузки'} {job.state==='uploading' ? `${job.progress}%` : ''}</span></li>)}</ul></>}
  </div>
}
