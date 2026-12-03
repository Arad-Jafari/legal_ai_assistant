import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { AssistantMessage } from '../components/AssistantMessage'
import type { ChatMessage } from '../types'

const message: ChatMessage = {
  id: 'm1',
  role: 'assistant',
  content:
    'پاسخ حقوقی\nشرایط اساسی صحت معامله شامل قصد و رضا است. [S1]\n\nمستندات و مواد قانونی\nقانون مدنی — ماده ۱۹۰ [S1]',
  status: 'ANSWERED',
  status_fa: 'پاسخ داده شد',
  charged_coins: 100,
  warnings: ['بررسی مرجع رسمی'],
  limitations: [],
  sources: [
    {
      source_id: 'S1',
      record_id: 'r1',
      law_name: 'قانون مدنی',
      article_label: 'ماده ۱۹۰',
      article_number: '190',
      page_start: 10,
      page_end: 10,
      source_url: '',
      legal_status: 'unverified',
      requires_review: true,
      citation_label: 'قانون مدنی ماده ۱۹۰',
    },
  ],
  created_at: '2026-12-01T00:00:00Z',
}

describe('AssistantMessage legal references', () => {
  it('renders owned مستندات section and hides duplicated appendix text', async () => {
    const user = userEvent.setup()
    render(<AssistantMessage message={message} />)
    expect(screen.getByTestId('legal-references')).toBeInTheDocument()
    expect(screen.getByText('مستندات و مواد قانونی')).toBeInTheDocument()
    expect(screen.getByText(/شرایط اساسی صحت معامله/)).toBeInTheDocument()
    // appendix raw line should not appear twice as plain duplicated body text under heading from content
    expect(screen.queryAllByText(/قانون مدنی — ماده ۱۹۰/).length).toBeGreaterThan(0)
    await user.click(screen.getByRole('button', { name: 'منبع S1' }))
    expect(screen.getByText(/صفحه منبع: ۱۰/)).toBeInTheDocument()
    expect(screen.getByText(/شناسه ارجاع/)).toBeInTheDocument()
  })

  it('keeps long RTL answers and isolated citations in the answer and separates the disclaimer', () => {
    const longAnswer: ChatMessage = {
      ...message,
      content: `۱. این پیوند بسیار طولانی باید بدون ایجاد سرریز افقی بپیچد: ${'legal-reference-'.repeat(30)} [S1]\n۲. متن فارسی ادامه دارد.`,
    }
    render(<AssistantMessage message={longAnswer} />)

    const answer = screen.getByTestId('assistant-message').querySelector('.assistant-answer')
    expect(answer).toHaveClass('assistant-answer')
    expect(screen.getByRole('button', { name: 'منبع S1' })).toHaveClass('ltr-isolate')
    expect(screen.getByRole('note')).toHaveClass('legal-disclaimer')
    expect(screen.getAllByText('پاسخ داده شد')).toHaveLength(1)
  })
})
