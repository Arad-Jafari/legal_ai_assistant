import { describe, expect, it } from 'vitest'
import {
  formatSourceHeadline,
  formatSourcePage,
  splitLegalReferenceSection,
  toPersianDigits,
} from '../lib/legalReferences'
import type { Source } from '../types'

const sample: Source = {
  source_id: 'S1',
  record_id: 'r1',
  law_name: 'قانون مدنی',
  instrument_label: '',
  article_label: 'ماده ۱۹۰',
  article_number: '190',
  page_start: 10,
  page_end: 10,
  source_url: '',
  legal_status: 'unverified',
  requires_review: true,
  citation_label: 'قانون مدنی ماده ۱۹۰',
}

describe('legalReferences helpers', () => {
  it('formats Persian digits and headlines from owned metadata', () => {
    expect(toPersianDigits(190)).toBe('۱۹۰')
    expect(formatSourceHeadline(sample)).toBe('قانون مدنی — ماده ۱۹۰')
    expect(formatSourcePage(sample)).toBe('۱۰')
  })

  it('splits appendix so React can render structured cards', () => {
    const content = 'پاسخ حقوقی\nمتن. [S1]\n\nمستندات و مواد قانونی\nقانون مدنی — ماده ۱۹۰ [S1]'
    const split = splitLegalReferenceSection(content)
    expect(split.hasAppendix).toBe(true)
    expect(split.body).toContain('[S1]')
    expect(split.body).not.toContain('مستندات و مواد قانونی')
  })

  it('omits invented hierarchy when metadata lacks clause fields', () => {
    const sparse: Source = { ...sample, article_label: '', article_number: '10', page_start: null, page_end: null }
    expect(formatSourceHeadline(sparse)).toBe('قانون مدنی — ماده ۱۰')
    expect(formatSourcePage(sparse)).toBeNull()
  })
})
