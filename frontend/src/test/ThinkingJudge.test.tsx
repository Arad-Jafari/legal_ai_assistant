import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ThinkingJudge } from '../components/ThinkingJudge'

describe('ThinkingJudge', () => {
  it('renders Persian processing status and SVG judge when active', () => {
    render(<ThinkingJudge active />)
    expect(screen.getByTestId('thinking-judge')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByText('در حال بررسی سؤال شما...')).toBeInTheDocument()
    expect(screen.getByText('دستیار تکس یار در حال آماده‌سازی پاسخ شماست.')).toBeInTheDocument()
    expect(screen.getByTestId('thinking-judge-svg')).toBeInTheDocument()
    expect(screen.getByTestId('judge-hat')).toBeInTheDocument()
    expect(screen.getByTestId('judge-wig')).toBeInTheDocument()
    expect(screen.getByTestId('judge-gavel')).toBeInTheDocument()
    expect(screen.getByTestId('judge-book')).toBeInTheDocument()
    expect(screen.getByTestId('judge-eyes')).toBeInTheDocument()
    expect(screen.getByTestId('judge-write-arm')).toBeInTheDocument()
  })

  it('renders nothing when inactive', () => {
    const { container } = render(<ThinkingJudge active={false} />)
    expect(container).toBeEmptyDOMElement()
  })
})
