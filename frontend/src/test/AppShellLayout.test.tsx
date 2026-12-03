import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { AppShell } from '../components/AppShell'
import * as apiMod from '../services/api'
import { authenticatedUser, emptyConversationsPage } from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: authenticatedUser,
    loading: false,
    logout: vi.fn(),
    refreshMe: vi.fn(),
  }),
}))

describe('AppShell layout', () => {
  beforeEach(() => {
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(
      apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'),
    )
  })

  it('places conversation sidebar, coin chip, and account menu', async () => {
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <Routes>
          <Route
            path="/chat"
            element={(
              <AppShell>
                <div>محتوای آزمایشی</div>
              </AppShell>
            )}
          />
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByTestId('app-shell')).toBeInTheDocument())
    expect(screen.getByTestId('conversation-sidebar')).toBeInTheDocument()
    expect(screen.getAllByTestId('coin-balance').length).toBeGreaterThan(0)
    expect(screen.getByTestId('account-menu')).toBeInTheDocument()
    expect(screen.getByLabelText('گفتگوی جدید')).toBeInTheDocument()
    expect(screen.getByText('محتوای آزمایشی')).toBeInTheDocument()
  })

  it('collapses and expands the left sidebar on desktop toggle', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <AppShell>
          <div>محتوا</div>
        </AppShell>
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByTestId('sidebar-collapse-toggle')).toBeInTheDocument())
    const toggle = screen.getByTestId('sidebar-collapse-toggle')
    await user.click(toggle)
    expect(screen.getByTestId('conversation-sidebar').className).toContain('app-sidebar-collapsed')
    await user.click(toggle)
    expect(screen.getByTestId('conversation-sidebar').className).not.toContain('app-sidebar-collapsed')
  })

  it('opens the mobile conversation drawer and closes it from backdrop or Escape', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <AppShell>
          <div>محتوا</div>
        </AppShell>
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByLabelText('منوی گفتگوها')).toHaveAttribute('aria-expanded', 'false'))
    const trigger = screen.getByLabelText('منوی گفتگوها')
    await user.click(trigger)
    expect(screen.getByTestId('conversation-sidebar').className).toContain('app-sidebar-mobile-open')
    expect(screen.getByRole('dialog', { name: 'فهرست گفتگوها' })).toBeInTheDocument()
    expect(screen.getByLabelText('گفتگوی جدید')).toHaveFocus()
    await user.keyboard('{Escape}')
    expect(screen.getByTestId('conversation-sidebar').className).not.toContain('app-sidebar-mobile-open')
    expect(trigger).toHaveFocus()

    await user.click(trigger)
    await user.click(screen.getByLabelText('بستن فهرست گفتگوها'))
    expect(screen.getByTestId('conversation-sidebar').className).not.toContain('app-sidebar-mobile-open')
    expect(trigger).toHaveFocus()
  })
})
