import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AppErrorBoundary } from '../components/AppErrorBoundary'
import { ChatPage } from '../pages/ChatPage'
import * as apiMod from '../services/api'
import {
  authenticatedUser,
  emptyConversationsPage,
  emptyMessages,
  messageHistory,
} from './fixtures/apiResponses'

const authState = {
  user: authenticatedUser,
  refreshMe: vi.fn().mockResolvedValue(undefined),
  logout: vi.fn(),
}

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: authState.user,
    loading: false,
    refreshMe: authState.refreshMe,
    logout: authState.logout,
    login: vi.fn(),
    register: vi.fn(),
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
          </Routes>
        </MemoryRouter>
      </AppErrorBoundary>
    </QueryClientProvider>,
  )
}

describe('ThinkingJudge request lifecycle', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    authState.refreshMe = vi.fn().mockResolvedValue(undefined)
    vi.spyOn(apiMod, 'apiList').mockImplementation(async (path: string) => {
      if (path.includes('/messages/')) return { items: emptyMessages }
      return apiMod.extractListResults(emptyConversationsPage, 'گفتگوها')
    })
  })

  it('shows no judge while idle', async () => {
    renderChat('/chat')
    await waitFor(() => expect(screen.getByTestId('chat-workspace')).toBeInTheDocument())
    expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument()
    expect(screen.getByText('چطور می‌تونم کمکت کنم؟')).toBeInTheDocument()
  })

  it('shows judge while request is pending and removes it after success', async () => {
    const user = userEvent.setup()
    let resolveMsg!: (value: unknown) => void
    const pending = new Promise((resolve) => {
      resolveMsg = resolve
    })

    vi.spyOn(apiMod, 'api').mockImplementation(async (path: string, options?) => {
      if (path === '/api/v1/conversations/' && options?.method === 'POST') {
        return {
          id: '33333333-3333-3333-3333-333333333333',
          title: 'گفتگوی جدید',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
      }
      if (path.includes('/messages/') && options?.method === 'POST') {
        await pending
        return {
          message: messageHistory[1],
          charged_coins: 100,
          wallet: { available_balance: 300 },
        }
      }
      return {}
    })

    renderChat('/chat')
    await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())

    await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'سؤال آزمایشی برای قاضی')
    await user.click(screen.getByRole('button', { name: 'ارسال سؤال' }))

    await waitFor(() => expect(screen.getByTestId('thinking-judge')).toBeInTheDocument())
    expect(screen.getByText('سؤال آزمایشی برای قاضی')).toBeInTheDocument()

    resolveMsg(undefined)

    await waitFor(() => expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('assistant-message')).toBeInTheDocument())
  })

  it('removes judge after provider failure and preserves the draft', async () => {
    const user = userEvent.setup()
    vi.spyOn(apiMod, 'api').mockImplementation(async (path: string, options?) => {
      if (path === '/api/v1/conversations/' && options?.method === 'POST') {
        return {
          id: '44444444-4444-4444-4444-444444444444',
          title: 'گفتگوی جدید',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
      }
      if (path.includes('/messages/') && options?.method === 'POST') {
        throw { code: 'PROVIDER_ERROR', message: 'ارتباط با سرویس هوش مصنوعی برقرار نشد.' }
      }
      return {}
    })

    renderChat('/chat')
    await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())
    await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'سؤال ناموفق')
    await user.click(screen.getByRole('button', { name: 'ارسال سؤال' }))

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('ارتباط با سرویس هوش مصنوعی برقرار نشد.'))
    expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument()
    expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toHaveValue('سؤال ناموفق')
    expect(screen.queryByTestId('user-message')).not.toBeInTheDocument()
  })

  it('offers an explicit retry and reuses the idempotency key after a network failure', async () => {
    const user = userEvent.setup()
    const posts: Array<{ content: string; idempotency_key: string }> = []
    vi.spyOn(apiMod, 'api').mockImplementation(async (path: string, options?) => {
      if (path === '/api/v1/conversations/' && options?.method === 'POST') {
        return {
          id: '77777777-7777-4777-8777-777777777777',
          title: 'گفتگوی جدید',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
      }
      if (path.includes('/messages/') && options?.method === 'POST') {
        posts.push(options.json as { content: string; idempotency_key: string })
        if (posts.length === 1) {
          throw { code: 'NETWORK_ERROR', message: 'ارتباط با سرور برقرار نشد.' }
        }
        return { message: messageHistory[1], charged_coins: 100, wallet: { available_balance: 300 } }
      }
      return {}
    })

    renderChat('/chat')
    await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())
    await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'پرسش برای تلاش مجدد')
    await user.click(screen.getByRole('button', { name: 'ارسال سؤال' }))
    const retryButton = await screen.findByRole('button', { name: 'تلاش دوباره' })
    fireEvent.click(retryButton)

    await waitFor(() => expect(posts).toHaveLength(2))
    await waitFor(() => expect(screen.getByTestId('assistant-message')).toBeInTheDocument())
    expect(posts).toHaveLength(2)
    expect(posts[0].content).toBe(posts[1].content)
    expect(posts[0].idempotency_key).toBe(posts[1].idempotency_key)
  })

  it('submits chat with getRandomValues fallback when randomUUID is unavailable', async () => {
    const user = userEvent.setup()
    const originalCrypto = globalThis.crypto
    const getRandomValues = originalCrypto.getRandomValues.bind(originalCrypto)
    Object.defineProperty(globalThis, 'crypto', {
      configurable: true,
      value: { getRandomValues },
    })

    const messagePosts: unknown[] = []
    vi.spyOn(apiMod, 'api').mockImplementation(async (path: string, options?) => {
      if (path === '/api/v1/conversations/' && options?.method === 'POST') {
        return {
          id: '66666666-6666-4666-8666-666666666666',
          title: 'گفتگوی جدید',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
      }
      if (path.includes('/messages/') && options?.method === 'POST') {
        messagePosts.push(options.json)
        return {
          message: messageHistory[1],
          charged_coins: 100,
          wallet: { available_balance: 300 },
        }
      }
      return {}
    })

    try {
      renderChat('/chat')
      await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())
      await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'سؤال بدون randomUUID')
      await user.click(screen.getByRole('button', { name: 'ارسال سؤال' }))

      await waitFor(() => expect(screen.getByTestId('assistant-message')).toBeInTheDocument())
      expect(messagePosts).toHaveLength(1)
      const body = messagePosts[0] as { content: string; idempotency_key: string }
      expect(body.content).toBe('سؤال بدون randomUUID')
      expect(body.idempotency_key).toMatch(
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
      )
      expect(globalThis.crypto).not.toHaveProperty('randomUUID')
    } finally {
      Object.defineProperty(globalThis, 'crypto', {
        configurable: true,
        value: originalCrypto,
      })
    }
  })

  it('shows a Persian error and keeps the draft when UUID generation is impossible', async () => {
    const user = userEvent.setup()
    const originalCrypto = globalThis.crypto
    Object.defineProperty(globalThis, 'crypto', {
      configurable: true,
      value: undefined,
    })
    const apiSpy = vi.spyOn(apiMod, 'api')

    try {
      renderChat('/chat')
      await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())
      await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'متن حفظ‌شده')
      await user.click(screen.getByRole('button', { name: 'ارسال سؤال' }))

      await waitFor(() =>
        expect(screen.getByRole('alert')).toHaveTextContent(/شناسه امن درخواست/),
      )
      expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toHaveValue('متن حفظ‌شده')
      expect(apiSpy).not.toHaveBeenCalled()
      expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument()
    } finally {
      Object.defineProperty(globalThis, 'crypto', {
        configurable: true,
        value: originalCrypto,
      })
    }
  })

  it('prevents duplicate submissions while pending', async () => {
    const user = userEvent.setup()
    let calls = 0
    let resolveMsg!: (value: unknown) => void
    const pending = new Promise((resolve) => {
      resolveMsg = resolve
    })

    vi.spyOn(apiMod, 'api').mockImplementation(async (path: string, options?) => {
      if (path === '/api/v1/conversations/' && options?.method === 'POST') {
        return {
          id: '55555555-5555-5555-5555-555555555555',
          title: 'گفتگوی جدید',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
      }
      if (path.includes('/messages/') && options?.method === 'POST') {
        calls += 1
        await pending
        return { message: null, charged_coins: 0, wallet: { available_balance: 400 } }
      }
      return {}
    })

    renderChat('/chat')
    await waitFor(() => expect(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/)).toBeInTheDocument())
    await user.type(screen.getByPlaceholderText(/سؤال حقوقی یا مالی/), 'جلوگیری از ارسال تکراری')
    const sendBtn = screen.getByRole('button', { name: 'ارسال سؤال' })
    await user.click(sendBtn)
    await user.click(sendBtn)
    await waitFor(() => expect(screen.getByTestId('thinking-judge')).toBeInTheDocument())
    expect(calls).toBe(1)
    resolveMsg(undefined)
    await waitFor(() => expect(screen.queryByTestId('thinking-judge')).not.toBeInTheDocument())
  })
})
