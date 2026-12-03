import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { CheckoutPage } from '../pages/CheckoutPage'
import * as apiMod from '../services/api'
import { authenticatedUser, emptyConversationsPage } from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: authenticatedUser, refreshMe: vi.fn() }) }))
const preview = { plan: { code: 'pro', name_fa: 'حرفه‌ای', coin_allocation: 4000 }, original_amount: 990000,
  discount_amount: 990000, final_amount: 0, currency: 'IRR', coupon_code: 'BATAX100', upgrade_policy_fa: 'سیاست ارتقا', payment_note_fa: null }

describe('Checkout coupon state', () => {
  beforeEach(() => {
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'))
  })

  it('clears a previously valid discount after editing or rejected validation', async () => {
    const api = vi.spyOn(apiMod, 'api').mockResolvedValue(preview)
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    const confirm = screen.getByRole('button', { name: 'تأیید و فعال‌سازی' })
    await waitFor(() => expect(confirm).toBeEnabled())
    await userEvent.type(screen.getByRole('textbox', { name: 'کد تخفیف' }), 'BAD')
    expect(confirm).toBeDisabled()
    api.mockRejectedValueOnce({ code: 'INVALID_COUPON', message: 'کد تخفیف معتبر نیست.' })
    await userEvent.click(screen.getByRole('button', { name: 'اعمال کد' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('کد تخفیف معتبر نیست.')
    expect(confirm).toBeDisabled()
    expect(screen.queryByText('کد تخفیف با موفقیت اعمال شد.')).toBeNull()
    expect(api.mock.calls.every(([path]) => path === '/api/v1/checkout/preview/')).toBe(true)
  })

  it('ignores a stale in-flight preview after the coupon input changes', async () => {
    let resolve!: (value: typeof preview) => void
    vi.spyOn(apiMod, 'api').mockImplementation(() => new Promise(resolveFn => { resolve = resolveFn }))
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    await userEvent.type(screen.getByRole('textbox', { name: 'کد تخفیف' }), 'OTHER')
    resolve(preview)
    await waitFor(() => expect(screen.getByRole('button', { name: 'تأیید و فعال‌سازی' })).toBeDisabled())
    expect(screen.queryByText(/مبلغ نهایی/)).toBeNull()
  })

  it('uses the server preview coupon and submits no client-side prices', async () => {
    const api = vi.spyOn(apiMod, 'api').mockResolvedValueOnce({ ...preview, final_amount: 990000, coupon_code: null }).mockResolvedValueOnce(preview)
      .mockResolvedValueOnce({ status: 'COMPLETED', message: 'فعال شد' })
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    await screen.findByText(/مبلغ نهایی/)
    await userEvent.type(screen.getByRole('textbox', { name: 'کد تخفیف' }), 'BATAX100')
    await userEvent.click(screen.getByRole('button', { name: 'اعمال کد' }))
    await screen.findByText('کد تخفیف با موفقیت اعمال شد.')
    await userEvent.click(screen.getByRole('button', { name: 'تأیید و فعال‌سازی' }))
    await waitFor(() => expect(api).toHaveBeenCalledWith('/api/v1/orders/', expect.objectContaining({
      json: { plan_code: 'pro', coupon_code: 'BATAX100', idempotency_key: expect.any(String) },
    })))
  })

  it('reuses the order idempotency key after an uncertain checkout failure', async () => {
    const api = vi.spyOn(apiMod, 'api')
      .mockResolvedValueOnce(preview)
      .mockResolvedValueOnce(preview)
      .mockRejectedValueOnce({ code: 'NETWORK_ERROR', message: 'ارتباط با سرور برقرار نشد.' })
      .mockResolvedValueOnce({ status: 'COMPLETED', message: 'فعال شد' })
    render(<MemoryRouter><CheckoutPage /></MemoryRouter>)
    await screen.findByText(/مبلغ نهایی/)
    await userEvent.type(screen.getByRole('textbox', { name: 'کد تخفیف' }), 'BATAX100')
    await userEvent.click(screen.getByRole('button', { name: 'اعمال کد' }))
    await screen.findByText('کد تخفیف با موفقیت اعمال شد.')
    const confirm = screen.getByRole('button', { name: 'تأیید و فعال‌سازی' })
    await userEvent.click(confirm)
    await screen.findByRole('alert')
    await userEvent.click(confirm)
    await waitFor(() => expect(api.mock.calls.filter(([path]) => path === '/api/v1/orders/')).toHaveLength(2))
    const orderCalls = api.mock.calls.filter(([path]) => path === '/api/v1/orders/')
    expect(orderCalls[0][1]?.json).toEqual(orderCalls[1][1]?.json)
  })
})
