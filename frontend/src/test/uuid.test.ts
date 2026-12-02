import { afterEach, describe, expect, it, vi } from 'vitest'
import { createUuidV4, UuidGenerationError, UUID_UNAVAILABLE_FA } from '../lib/uuid'

const UUID_V4_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

describe('createUuidV4', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('uses crypto.randomUUID in a secure-context style Crypto', () => {
    const randomUUID = vi.fn(() => '11111111-1111-4111-8111-111111111111')
    const getRandomValues = vi.fn()
    const id = createUuidV4({
      randomUUID,
      getRandomValues,
    } as unknown as Crypto)
    expect(id).toBe('11111111-1111-4111-8111-111111111111')
    expect(randomUUID).toHaveBeenCalledOnce()
    expect(getRandomValues).not.toHaveBeenCalled()
  })

  it('falls back to getRandomValues when randomUUID is missing (insecure context)', () => {
    let call = 0
    const getRandomValues = vi.fn((arr: Uint8Array) => {
      for (let i = 0; i < arr.length; i += 1) {
        arr[i] = (call + i) % 256
      }
      call += 17
      return arr
    })
    const id = createUuidV4({
      getRandomValues,
    } as unknown as Crypto)
    expect(id).toMatch(UUID_V4_RE)
    expect(getRandomValues).toHaveBeenCalledOnce()
  })

  it('produces distinct UUIDs via getRandomValues fallback', () => {
    const pool = crypto.getRandomValues(new Uint8Array(64))
    let offset = 0
    const getRandomValues = vi.fn((arr: Uint8Array) => {
      for (let i = 0; i < arr.length; i += 1) {
        arr[i] = pool[(offset + i) % pool.length]!
      }
      offset += 13
      return arr
    })
    const a = createUuidV4({ getRandomValues } as unknown as Crypto)
    const b = createUuidV4({ getRandomValues } as unknown as Crypto)
    expect(a).toMatch(UUID_V4_RE)
    expect(b).toMatch(UUID_V4_RE)
    expect(a).not.toBe(b)
  })

  it('throws a Persian UuidGenerationError when no secure RNG exists', () => {
    expect(() => createUuidV4(null)).toThrow(UuidGenerationError)
    expect(() => createUuidV4(null)).toThrow(UUID_UNAVAILABLE_FA)
    expect(() => createUuidV4({} as Crypto)).toThrow(UUID_UNAVAILABLE_FA)
  })

  it('never calls Math.random', () => {
    const mathSpy = vi.spyOn(Math, 'random')
    createUuidV4({
      getRandomValues: ((arr: ArrayBufferView) => {
        const view = arr as Uint8Array
        for (let i = 0; i < view.length; i += 1) view[i] = i & 0xff
        return arr
      }) as Crypto['getRandomValues'],
    } as unknown as Crypto)
    expect(mathSpy).not.toHaveBeenCalled()
  })
})
