import { sha256Blob } from './sha256.ts'

export async function authorizedFetch(url: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers)
  const response = await fetch(url, { ...init, headers, credentials: 'include', cache: 'no-store' })
  if (response.status === 401) { if (typeof window !== 'undefined') window.dispatchEvent(new Event('music-session-expired')); throw new Error('Войдите в аккаунт') }
  if (response.status === 503) throw new Error('Доступ на запись не настроен на сервере')
  return response
}
export async function uploadAudio(baseUrl: string, folder: string, blob: Blob, name: string) {
  const body = new FormData()
  body.append('files', blob, name)
  const headers = new Headers({ 'X-File-Size': String(blob.size) })
  headers.set('X-Content-SHA256', await sha256Blob(blob))
  const response = await authorizedFetch(`${baseUrl.replace(/\/$/, '')}/api/upload?path=${encodeURIComponent(folder)}`, { method: 'POST', headers, body })
  if (!response.ok) throw new Error(`Ошибка загрузки ${name}: ${response.status}`)
  return response
}
