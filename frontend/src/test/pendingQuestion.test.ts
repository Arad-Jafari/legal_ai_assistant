import { describe, expect, it } from 'vitest'
import { clearPendingQuestion, loadPendingQuestion, savePendingQuestion } from '../services/api'

describe('pending question', () => {
  it('preserves guest question in sessionStorage', () => {
    clearPendingQuestion()
    savePendingQuestion('شرایط اعتبار قرارداد خصوصی چیست؟')
    expect(loadPendingQuestion()).toBe('شرایط اعتبار قرارداد خصوصی چیست؟')
    clearPendingQuestion()
    expect(loadPendingQuestion()).toBeNull()
  })
})
