import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AppErrorBoundary } from '../components/AppErrorBoundary'
import { ChatPage } from '../pages/ChatPage'
import { LoginPage } from '../pages/LoginPage'
import * as apiMod from '../services/api'
import {
  authenticatedUser,
  conversationsPageWithHistory,
  emptyConversationsPage,
  emptyMessages,
  malformedListPayload,
  messageHistory,
} from './fixtures/apiResponses'

const authState = {
  user: authenticatedUser as typeof authenticatedUser | null,
  loading: false,
  login: vi.fn(),
  logout: vi.fn(),
  register: vi.fn(),
  refreshMe: vi.fn(),
}

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    get user() {
      return authState.user
    },
    get loading() {
      return authState.loading
    },
    login: (...args: unknown[]) => authState.login(...args),
    logout: (...args: unknown[]) => authState.logout(...args),
    register: (...args: unknown[]) => authState.register(...args),
    refreshMe: (...args: unknown[]) => authState.refreshMe(...args),
  }),
}))

function renderChat(path = '/chat') {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <AppErrorBoundary>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/chat/:conversationId" element={<ChatPage />} />
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </MemoryRouter>
      </AppErrorBoundary>
    </QueryClientProvider>,
  )
}

describe('ChatPage with real API response shapes', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    authState.user = authenticatedUser
    authState.loading = false
    authState.login = vi.fn()
    authState.logout = vi.fn()
    authState.register = vi.fn()
    authState.refreshMe = vi.fn()
  })

  it('renders with empty paginated conversation history and wallet balance', async () => {
    vi.spyOn(apiMod, 'apiList').mockImplementation(async (path: string) => {
      if (path.includes('/conversations/') && path.endsWith('/messages/')) {
        return { items: emptyMessages }
      }
      if (path.includes('/conversations/')) {
        return apiMod.extractListResults(emptyConversationsPage, 'گفتگوها')
      }
      throw new Error(`unexpected path ${path}`)
    })

    renderChat('/chat')

    await waitFor(() => {
      expect(screen.getByText('هنوز گفتگویی ثبت نشده است.')).toBeInTheDocument()
    })
    expect(screen.getByText('چطور می‌تونم کمکت کنم؟')).toBeInTheDocument()
    expect(screen.getByTestId('chat-workspace')).toBeInTheDocument()
    expect(screen.getAllByText(/۴۰۰ تکس کوین/).length).toBeGreaterThan(0)
    expect(screen.getAllByText('گفتگوی جدید').length).toBeGreaterThan(0)
    expect(screen.queryByText('خطایی در نمایش صفحه رخ داده است')).not.toBeInTheDocument()
    expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument()
  })

  it('renders existing paginated conversations and message history', async () => {
    vi.spyOn(apiMod, 'apiList').mockImplementation(async (path: string) => {
      if (path.includes('/messages/')) {
        return { items: messageHistory }
      }
      return apiMod.extractListResults(conversationsPageWithHistory, 'گفتگوها')
    })

    renderChat(`/chat/${conversationsPageWithHistory.results[0].id}`)

    await waitFor(() => {
      expect(screen.getAllByText('مالیات بر ارزش افزوده').length).toBeGreaterThan(0)
    })
    expect(screen.getByText('قانون مالیات‌های مستقیم')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByText('مالیات بر ارزش افزوده چیست؟')).toBeInTheDocument()
    })
    expect(screen.getByText(/پاسخ آزمایشی با منبع/)).toBeInTheDocument()
  })

  it('shows an explicit error for malformed conversation payloads', async () => {
    vi.spyOn(apiMod, 'apiList').mockImplementation(async () => {
      return apiMod.extractListResults(malformedListPayload, 'فهرست گفتگوها')
    })

    renderChat('/chat')

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('پاسخ سرور برای فهرست گفتگوها معتبر نیست.')
    })
    expect(screen.getByText('تلاش مجدد')).toBeInTheDocument()
  })

  it('survives refresh of authenticated /chat with paginated list', async () => {
    const spy = vi.spyOn(apiMod, 'apiList').mockResolvedValue(
      apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'),
    )
    const { unmount } = renderChat('/chat')
    await waitFor(() => expect(spy).toHaveBeenCalled())
    unmount()
    renderChat('/chat')
    await waitFor(() => {
      expect(screen.getByText('چطور می‌تونم کمکت کنم؟')).toBeInTheDocument()
    })
  })

  it('shows loading state while conversations are fetching', async () => {
    let resolveList!: (value: apiMod.ListFetchResult<unknown>) => void
    vi.spyOn(apiMod, 'apiList').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveList = resolve
        }),
    )

    renderChat('/chat')
    expect(screen.getByText('در حال بارگذاری گفتگوها...')).toBeInTheDocument()
    resolveList(apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'))
    await waitFor(() => {
      expect(screen.getByText('هنوز گفتگویی ثبت نشده است.')).toBeInTheDocument()
    })
  })
})

describe('Login followed by navigation to /chat', () => {
  beforeEach(() => {
    authState.user = null
    authState.loading = false
    authState.login = vi.fn().mockImplementation(async () => {
      authState.user = authenticatedUser
    })
  })

  it('navigates to /chat after successful login', async () => {
    const user = userEvent.setup()
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(
      apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'),
    )

    render(
      <QueryClientProvider client={new QueryClient()}>
        <AppErrorBoundary>
          <MemoryRouter initialEntries={['/login']}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/chat" element={<ChatPage />} />
            </Routes>
          </MemoryRouter>
        </AppErrorBoundary>
      </QueryClientProvider>,
    )

    await user.type(screen.getByLabelText('ایمیل'), 'demo@example.com')
    await user.type(screen.getByLabelText('رمز عبور'), 'Secret123!')
    await user.click(screen.getByRole('button', { name: 'ورود به حساب کاربری' }))

    await waitFor(() => {
      expect(authState.login).toHaveBeenCalled()
    })
    await waitFor(() => {
      expect(screen.getAllByText('گفتگوی جدید').length).toBeGreaterThan(0)
    })
  })
})
