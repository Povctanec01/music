import assert from 'node:assert/strict'
import { test } from 'node:test'
import { loadFavorites, saveFavorites, setStorageUser } from '../src/storage.ts'

test('switching accounts never inherits favorites from the previous user', () => {
  const saved = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => saved.set(key, value),
  } })
  setStorageUser('alice'); saveFavorites(['alice-private'])
  setStorageUser('bob'); assert.deepEqual(loadFavorites(), [])
  saveFavorites(['bob-private'])
  setStorageUser('alice'); assert.deepEqual(loadFavorites(), ['alice-private'])
  setStorageUser(''); assert.deepEqual(loadFavorites(), [])
})
