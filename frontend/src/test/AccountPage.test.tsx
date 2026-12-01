import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AccountPage } from '../pages/AccountPage'
import * as apiMod from '../services/api'
import {
  authenticatedUser,
  emptyConversationsPage,
  plansPaginated,
} from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: authenticatedUser,
    loading: false,
    logout: vi.fn(),
    refreshMe: vi.fn(),
  }),
}))

describe('AccountPage dashboard', () => {
  it('shows plan section and upgrade navigation for free users', async () => {
    vi.spyOn(apiMod, 'apiList').mockImplementation(async (path: string) => {
      if (path.includes('/plans')) {
        return apiMod.extractListResults(plansPaginated, 'پلن‌ها')
      }
      return apiMod.extractListResults(emptyConversationsPage, 'گفتگوها')
    })

    render(
      <MemoryRouter>
        <AccountPage />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByTestId('account-dashboard')).toBeInTheDocument())
    expect(screen.getByText('اشتراک و پلن‌ها')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'ارتقا به پلن حرفه‌ای' })).toHaveAttribute('href', '/checkout/pro')
    expect(screen.getByText(/BATAX100/)).toBeInTheDocument()
  })
})
