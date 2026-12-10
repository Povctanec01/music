import { loadServerUrl } from './storage'

export async function accountRequest(path: string, body?: unknown) {
  const response = await fetch(`${loadServerUrl().replace(/\/$/, '')}/api/${path}`, {
    credentials: 'include', cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || 'Не удалось выполнить запрос')
  return data
}
