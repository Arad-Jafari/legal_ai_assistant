import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LegalResourcesPage } from '../pages/LegalResourcesPage'
import * as apiMod from '../services/api'
import { authenticatedUser, emptyConversationsPage } from './fixtures/apiResponses'

vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: authenticatedUser, logout: vi.fn() }) }))

describe('Presentation-only resources', () => {
  beforeEach(() => {
    vi.spyOn(apiMod, 'apiList').mockResolvedValue(apiMod.extractListResults(emptyConversationsPage, 'گفتگوها'))
    Object.defineProperties(HTMLDialogElement.prototype, {
      showModal: { configurable: true, value: function (this: HTMLDialogElement) { this.setAttribute('open', '') } },
      close: { configurable: true, value: function (this: HTMLDialogElement) { this.removeAttribute('open') } },
    })
  })

  it('clearly labels all seven future cards without uploads or source mutations', async () => {
    const request = vi.spyOn(apiMod, 'api')
    const { container } = render(<MemoryRouter><LegalResourcesPage /></MemoryRouter>)
    expect(container.querySelectorAll('.resource-card')).toHaveLength(7)
    expect(container.querySelectorAll('.resource-card .resource-badge')).toHaveLength(6)
    expect(container.querySelector('input[type="file"]')).toBeNull()
    expect(screen.getByText('XLSX')).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveAttribute('dir', 'rtl')
    expect(screen.getByRole('link', { name: 'منابع حقوقی من' })).toHaveAttribute('href', '/resources')
    await userEvent.click(screen.getByRole('button', { name: 'اسناد اختصاصی من — آشنایی با قابلیت آینده' }))
    expect(screen.getByRole('dialog')).toBeVisible()
    expect(screen.getByText(/هیچ فایل یا انتخابی ثبت نمی‌شود/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'متوجه شدم' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(request).not.toHaveBeenCalled()
  })

  it('opens a future library explanation using keyboard activation', async () => {
    render(<MemoryRouter><LegalResourcesPage /></MemoryRouter>)
    const card = screen.getByRole('button', { name: /آرای وحدت رویه و آرای قضایی/ })
    card.focus()
    await userEvent.keyboard('{Enter}')
    expect(screen.getByRole('dialog')).toHaveAccessibleName('آرای وحدت رویه و آرای قضایی')
  })
})
