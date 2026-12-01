import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { PricingPage } from '../pages/PricingPage'
import * as apiMod from '../services/api'
import { plansArray, plansPaginated } from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({ user: null, loading: false, logout: vi.fn() }),
}))

describe('PricingPage', () => {
  it('renders bare plan array responses', async () => {
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(apiMod.extractListResults(plansArray, 'پلن‌ها'))
    render(
      <MemoryRouter>
        <PricingPage />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByText('پلن رایگان')).toBeInTheDocument())
    expect(screen.getByText('پلن حرفه‌ای')).toBeInTheDocument()
    expect(screen.getByText(/۴۰۰ تکس کوین/)).toBeInTheDocument()
  })

  it('also unwraps paginated plan envelopes if returned', async () => {
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(apiMod.extractListResults(plansPaginated, 'پلن‌ها'))
    render(
      <MemoryRouter>
        <PricingPage />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByText('پلن حرفه‌ای')).toBeInTheDocument())
  })
})
