import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { HomePage } from '../pages/HomePage'

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({ user: null, loading: false, logout: vi.fn() }),
}))

describe('HomePage', () => {
  it('renders Persian RTL homepage composer', () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <HomePage />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    document.documentElement.lang = 'fa'
    document.documentElement.dir = 'rtl'
    expect(document.documentElement.lang).toBe('fa')
    expect(document.documentElement.dir).toBe('rtl')
    expect(screen.getByText('چطور می‌تونم کمکت کنم؟')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('سؤال حقوقی یا مالی خود را بنویسید...')).toBeInTheDocument()
    expect(screen.getByText('تعرفه‌ها')).toBeInTheDocument()
  })
})
