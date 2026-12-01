export type Wallet = {
  available_balance: number
  reserved_balance: number
  message_cost: number
  remaining_messages: number
  plan?: { code: string; name_fa: string } | null
}

export type User = {
  id: string
  email: string
  full_name: string
  date_joined: string
  wallet: Wallet | null
  plan: { code: string; name_fa: string; coin_allocation: number } | null
}

export type Conversation = {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export type Source = {
  source_id: string
  record_id: string
  law_name: string
  instrument_label?: string
  article_label: string
  article_number: string
  page_start: number | null
  page_end: number | null
  source_url: string
  legal_status: string
  requires_review: boolean
  citation_label: string
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: string
  status_fa?: string
  charged_coins: number
  warnings: string[]
  limitations: string[]
  sources?: Source[]
  created_at: string
}

export type Plan = {
  code: string
  name_fa: string
  description_fa: string
  coin_allocation: number
  message_cost: number
  message_capacity: number
  price_minor_units: number
  currency: string
  price_is_demonstration?: boolean
}

/** Django REST Framework PageNumberPagination envelope. */
export type PaginatedResponse<T> = {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

/** Loose list envelope used by some TaxYar endpoints (e.g. wallet transactions). */
export type ResultsEnvelope<T> = {
  results: T[]
}
