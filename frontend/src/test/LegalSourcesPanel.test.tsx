import { useState } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { LegalSourcesPanel } from '../components/LegalSourcesPanel'

function SourcesPanelHarness() {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>باز کردن مستندات</button>
      <LegalSourcesPanel open={open} sources={[]} onClose={() => setOpen(false)} />
    </>
  )
}

describe('LegalSourcesPanel keyboard access', () => {
  it('closes on Escape and restores focus to its opener', async () => {
    const user = userEvent.setup()
    render(<SourcesPanelHarness />)

    const trigger = screen.getByRole('button', { name: 'باز کردن مستندات' })
    await user.click(trigger)
    expect(screen.getByTestId('legal-sources-panel')).toBeInTheDocument()
    await user.keyboard('{Escape}')

    await waitFor(() => expect(screen.queryByTestId('legal-sources-panel')).toBeNull())
    expect(trigger).toHaveFocus()
  })
})
