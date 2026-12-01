import type { Source } from '../types'

const PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹'

export function toPersianDigits(value: string | number): string {
  return String(value).replace(/\d/g, (d) => PERSIAN_DIGITS[Number(d)] ?? d)
}

const HEADING_RE = /(?:^|\n)(?:#{1,3}\s*)?مستندات و مواد قانونی\s*(?:\n|$)/

/** Split model/app appendix so React can render structured source cards instead. */
export function splitLegalReferenceSection(content: string): { body: string; hasAppendix: boolean } {
  const match = HEADING_RE.exec(content)
  if (!match || match.index == null) {
    return { body: content, hasAppendix: false }
  }
  return {
    body: content.slice(0, match.index).trimEnd(),
    hasAppendix: true,
  }
}

export function formatSourceHeadline(source: Source): string {
  const parts: string[] = []
  const law = (source.law_name || source.instrument_label || '').trim()
  if (law) parts.push(law)
  const article = (source.article_label || '').trim()
  if (article) parts.push(article)
  else if ((source.article_number || '').trim()) {
    parts.push(`ماده ${toPersianDigits(source.article_number.trim())}`)
  }
  if (parts.length) return parts.join(' — ')
  return source.citation_label || source.record_id || source.source_id
}

export function formatSourcePage(source: Source): string | null {
  if (source.page_start == null) return null
  if (source.page_end != null && source.page_end !== source.page_start) {
    return `${toPersianDigits(source.page_start)}–${toPersianDigits(source.page_end)}`
  }
  return toPersianDigits(source.page_start)
}
