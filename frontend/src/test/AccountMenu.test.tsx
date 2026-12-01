import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AccountMenu } from '../components/AccountMenu'
import { AppShell } from '../components/AppShell'
import * as apiMod from '../services/api'
import { authenticatedUser, emptyConversationsPage } from './fixtures/apiResponses'

const logout = vi.fn().mockResolvedValue(undefined)

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: authenticatedUser,
    loading: false,
    logout,
    refreshMe: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
  }),
}))

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location-path">{location.pathname}</div>
}

function ChatShellRoutes() {
  return (
    <Routes>
      <Route
        path="/chat"
        element={(
          <AppShell flushContent title="گفتگو">
            <div className="chat-workspace flex h-full min-h-0 flex-col" data-testid="chat-workspace">
              <div className="chat-scroll relative min-h-0 flex-1 overflow-y-auto px-4 py-5">
                محتوای گفتگو
              </div>
            </div>
            <LocationProbe />
          </AppShell>
        )}
      />
      <Route path="/account" element={<div>صفحه حساب<LocationProbe /></div>} />
      <Route path="/wallet" element={<div>صفحه کیف پول<LocationProbe /></div>} />
      <Route path="/pricing" element={<div>صفحه تعرفه<LocationProbe /></div>} />
      <Route path="/login" element={<div>صفحه ورود<LocationProbe /></div>} />
    </Routes>
  )
}

describe('AccountMenu navigation', () => {
  beforeEach(() => {
    logout.mockClear()
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(
      apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'),
    )
    vi.spyOn(window, 'confirm').mockReturnValue(true)
  })

  it('opens the account dropdown from the chat shell header', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <ChatShellRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByTestId('account-menu')).toBeInTheDocument())
    expect(screen.queryByTestId('account-menu-panel')).not.toBeInTheDocument()
    await user.click(screen.getByTestId('account-menu-trigger'))
    expect(screen.getByTestId('account-menu-panel')).toBeInTheDocument()
    expect(screen.getByTestId('account-menu-account')).toBeInTheDocument()
    expect(screen.getByTestId('account-menu-wallet')).toBeInTheDocument()
    expect(screen.getByTestId('account-menu-pricing')).toBeInTheDocument()
    expect(screen.getByTestId('account-menu-logout')).toBeInTheDocument()
  })

  it('navigates to account from the chat page menu', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <ChatShellRoutes />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('account-menu-trigger')).toBeInTheDocument())
    await user.click(screen.getByTestId('account-menu-trigger'))
    await user.click(screen.getByTestId('account-menu-account'))
    await waitFor(() => expect(screen.getByTestId('location-path')).toHaveTextContent('/account'))
    expect(screen.queryByTestId('account-menu-panel')).not.toBeInTheDocument()
  })

  it('navigates to wallet from the chat page menu', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <ChatShellRoutes />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('account-menu-trigger')).toBeInTheDocument())
    await user.click(screen.getByTestId('account-menu-trigger'))
    await user.click(screen.getByTestId('account-menu-wallet'))
    await waitFor(() => expect(screen.getByTestId('location-path')).toHaveTextContent('/wallet'))
  })

  it('navigates to pricing from the chat page menu', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <ChatShellRoutes />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('account-menu-trigger')).toBeInTheDocument())
    await user.click(screen.getByTestId('account-menu-trigger'))
    await user.click(screen.getByTestId('account-menu-pricing'))
    await waitFor(() => expect(screen.getByTestId('location-path')).toHaveTextContent('/pricing'))
  })

  it('logs out and redirects to login', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/chat']}>
        <ChatShellRoutes />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('account-menu-trigger')).toBeInTheDocument())
    await user.click(screen.getByTestId('account-menu-trigger'))
    await user.click(screen.getByTestId('account-menu-logout'))
    expect(logout).toHaveBeenCalled()
    await waitFor(() => expect(screen.getByTestId('location-path')).toHaveTextContent('/login'))
  })

  it('closes after outside click and Escape', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <div>
          <button type="button">خارج از منو</button>
          <AccountMenu />
        </div>
      </MemoryRouter>,
    )

    await user.click(screen.getByTestId('account-menu-trigger'))
    expect(screen.getByTestId('account-menu-panel')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'خارج از منو' }))
    await waitFor(() => expect(screen.queryByTestId('account-menu-panel')).not.toBeInTheDocument())

    await user.click(screen.getByTestId('account-menu-trigger'))
    expect(screen.getByTestId('account-menu-panel')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByTestId('account-menu-panel')).not.toBeInTheDocument())
  })

  it('supports keyboard open and arrow navigation', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <AccountMenu />
      </MemoryRouter>,
    )

    screen.getByTestId('account-menu-trigger').focus()
    await user.keyboard('{ArrowDown}')
    expect(screen.getByTestId('account-menu-panel')).toBeInTheDocument()
    expect(screen.getByTestId('account-menu-account')).toHaveFocus()
    await user.keyboard('{ArrowDown}')
    expect(screen.getByTestId('account-menu-wallet')).toHaveFocus()
    await user.keyboard('{ArrowUp}')
    expect(screen.getByTestId('account-menu-account')).toHaveFocus()
  })
})
