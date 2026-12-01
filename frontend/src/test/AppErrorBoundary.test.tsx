import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { AppErrorBoundary } from '../components/AppErrorBoundary'

function Boom(): never {
  throw new Error('a.find is not a function')
}

describe('AppErrorBoundary', () => {
  it('renders Persian fallback instead of a blank screen', async () => {
    const user = userEvent.setup()
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined)

    render(
      <AppErrorBoundary>
        <Boom />
      </AppErrorBoundary>,
    )

    expect(screen.getByText('خطایی در نمایش صفحه رخ داده است')).toBeInTheDocument()
    expect(
      screen.getByText('لطفاً دوباره تلاش کنید. در صورت ادامه مشکل، صفحه را بازخوانی کنید.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'تلاش مجدد' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'تلاش مجدد' }))
    // Component still throws on retry — boundary catches again (not blank).
    expect(screen.getByText('خطایی در نمایش صفحه رخ داده است')).toBeInTheDocument()

    spy.mockRestore()
  })
})
