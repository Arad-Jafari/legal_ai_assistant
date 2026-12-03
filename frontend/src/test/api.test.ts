import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, setAccessToken } from '../services/api'

describe('API request errors', () => {
  beforeEach(() => {
    setAccessToken(null)
    vi.restoreAllMocks()
  })
  afterEach(() => vi.unstubAllGlobals())

  it('turns an uncertain checkout network failure into a retryable API error', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockRejectedValueOnce(new TypeError('Failed to fetch')))

    await expect(api('/api/v1/orders/', {
      method: 'POST',
      auth: false,
      json: { plan_code: 'pro', coupon_code: 'BATAX100' },
    })).rejects.toMatchObject({
      code: 'NETWORK_ERROR',
      message: 'ارتباط با سرور برقرار نشد. اتصال را بررسی کنید و دوباره تلاش کنید.',
    })
  })

  it('does not throw a JSON parser error for a non-JSON server response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response('<html>bad gateway</html>', { status: 502 }),
    ))

    await expect(api('/api/v1/orders/', { auth: false })).rejects.toMatchObject({
      code: 'INVALID_RESPONSE',
      message: 'پاسخ سرور قابل پردازش نبود. لطفاً دوباره تلاش کنید.',
    })
  })
})
