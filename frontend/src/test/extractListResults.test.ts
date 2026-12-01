import { describe, expect, it } from 'vitest'
import { extractListResults, isPaginatedResponse } from '../services/api'
import {
  conversationsPageWithHistory,
  emptyConversationsPage,
  malformedListPayload,
  plansArray,
  plansPaginated,
  walletTransactionsEnvelope,
} from './fixtures/apiResponses'

describe('extractListResults', () => {
  it('unwraps DRF paginated conversation responses', () => {
    expect(isPaginatedResponse(emptyConversationsPage)).toBe(true)
    const empty = extractListResults(emptyConversationsPage, 'گفتگوها')
    expect(empty.items).toEqual([])
    expect(empty.page?.count).toBe(0)

    const filled = extractListResults<{ title: string }>(conversationsPageWithHistory, 'گفتگوها')
    expect(filled.items).toHaveLength(2)
    expect(filled.items[0].title).toBe('مالیات بر ارزش افزوده')
    expect(filled.page?.count).toBe(2)
  })

  it('accepts bare plan arrays and paginated plan envelopes', () => {
    expect(extractListResults(plansArray, 'پلن‌ها').items.map((p) => (p as { code: string }).code)).toEqual([
      'free',
      'pro',
    ])
    const page = extractListResults(plansPaginated, 'پلن‌ها')
    expect(page.items).toHaveLength(2)
    expect(page.page?.count).toBe(2)
  })

  it('unwraps wallet transaction { results } envelopes without count', () => {
    const tx = extractListResults(walletTransactionsEnvelope, 'تراکنش‌ها')
    expect(tx.items).toHaveLength(1)
    expect(tx.page).toBeUndefined()
  })

  it('rejects malformed payloads instead of returning []', () => {
    expect(() => extractListResults(malformedListPayload, 'گفتگوها')).toThrow()
    try {
      extractListResults(null, 'گفتگوها')
    } catch (err) {
      expect((err as { code: string }).code).toBe('INVALID_RESPONSE')
    }
  })
})
