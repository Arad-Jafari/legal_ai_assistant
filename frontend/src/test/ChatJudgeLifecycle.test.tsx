import { render, screen, waitFor } from '@testing-library/react'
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

  it('removes judge after provider failure', async () => {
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
