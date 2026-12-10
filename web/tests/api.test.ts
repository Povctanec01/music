import assert from 'node:assert/strict'
import { test } from 'node:test'
import { authorizedFetch, uploadAudio } from '../src/api.ts'

test('cookie sessions are included without leaking legacy keys, uploads retain checksums', async () => {
  const calls: Array<{ url: string; headers: Headers; credentials?: RequestCredentials }> = []
  Object.defineProperty(globalThis, 'fetch', { configurable: true, value: async (url: string, init: RequestInit) => {
    calls.push({ url, headers: new Headers(init.headers), credentials: init.credentials })
    return new Response('{}', { status: url.includes('expired') ? 401 : 200 })
  } })
  await authorizedFetch('http://server-a:8080/api/trash')
  await authorizedFetch('http://server-b:8080/api/trash')
  assert.equal(calls[0].headers.get('Authorization'), null)
  assert.equal(calls[1].headers.get('Authorization'), null)
  assert.equal(calls[0].credentials, 'include')
  await assert.rejects(authorizedFetch('http://server-a:8080/expired'), /Войдите/)
  await uploadAudio('http://server-a:8080', 'folder %', new Blob(['audio']), 'a.wav')
  assert.equal(calls[3].headers.get('X-File-Size'), '5')
  assert.match(calls[3].headers.get('X-Content-SHA256') ?? '', /^[0-9a-f]{64}$/)
  assert.match(calls[3].url, /folder%20%25/)
})
