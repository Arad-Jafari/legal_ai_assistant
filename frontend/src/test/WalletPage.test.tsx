import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { WalletPage } from '../pages/WalletPage'
import * as apiMod from '../services/api'
import {
  authenticatedUser,
  emptyConversationsPage,
  walletSnapshot,
  walletTransactionsEnvelope,
} from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: authenticatedUser,
    loading: false,
    logout: vi.fn(),
    refreshMe: vi.fn(),
  }),
}))

describe('WalletPage', () => {
  it('renders wallet balance and transaction envelope results', async () => {
    vi.spyOn(apiMod, 'api').mockResolvedValue(walletSnapshot)
    vi.spyOn(apiMod, 'apiList').mockImplementation(async (path: string) => {
      if (path.includes('/wallet/transactions')) {
        return apiMod.extractListResults(walletTransactionsEnvelope, 'تراکنش‌ها')
      }
      return apiMod.extractListResults(emptyConversationsPage, 'گفتگوها')
    })

    render(
      <MemoryRouter>
        <WalletPage />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getAllByTestId('coin-balance').length).toBeGreaterThan(0)
    })
    expect(screen.getAllByTestId('coin-balance')[0]).toHaveTextContent('۴۰۰ تکس کوین')
    expect(screen.getByText('هدیه ثبت‌نام')).toBeInTheDocument()
  })
})
