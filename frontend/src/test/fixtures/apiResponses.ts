import type { ChatMessage, Conversation, Plan, User, Wallet } from '../../types'

/** Actual DRF PageNumberPagination shape from GET /api/v1/conversations/ */
export const emptyConversationsPage = {
  count: 0,
  next: null,
  previous: null,
  results: [] as Conversation[],
}

export const conversationsPageWithHistory = {
  count: 2,
  next: null,
  previous: null,
  results: [
    {
      id: '11111111-1111-1111-1111-111111111111',
      title: 'مالیات بر ارزش افزوده',
      created_at: '2026-11-30T10:00:00Z',
      updated_at: '2026-11-30T11:00:00Z',
    },
    {
      id: '22222222-2222-2222-2222-222222222222',
      title: 'قانون مالیات‌های مستقیم',
      created_at: '2026-11-29T10:00:00Z',
      updated_at: '2026-11-29T11:00:00Z',
    },
  ] satisfies Conversation[],
}

/** Plans endpoint returns a bare array (not paginated). */
export const plansArray: Plan[] = [
  {
    code: 'free',
    name_fa: 'پلن رایگان',
    description_fa: '۴۰۰ تکس کوین هدیه برای شروع',
    coin_allocation: 400,
    message_cost: 100,
    message_capacity: 4,
    price_minor_units: 0,
    currency: 'IRR',
    price_is_demonstration: false,
  },
  {
    code: 'pro',
    name_fa: 'پلن حرفه‌ای',
    description_fa: '۴۰۰۰ تکس کوین برای ظرفیت بیشتر',
    coin_allocation: 4000,
    message_cost: 100,
    message_capacity: 40,
    price_minor_units: 990000,
    currency: 'IRR',
    price_is_demonstration: true,
  },
]

/** Hypothetical future paginated plans — frontend must still unwrap. */
export const plansPaginated = {
  count: 2,
  next: null,
  previous: null,
  results: plansArray,
}

export const walletSnapshot: Wallet = {
  available_balance: 400,
  reserved_balance: 0,
  message_cost: 100,
  remaining_messages: 4,
  plan: { code: 'free', name_fa: 'پلن رایگان' },
}

export const walletTransactionsEnvelope = {
  results: [
    {
      id: 'b186560c-9d40-4012-bea1-d82f51581ae6',
      description: 'هدیه ثبت‌نام',
      amount: 400,
      available_balance_after: 400,
      created_at: '2026-11-30T23:18:22.877074Z',
    },
  ],
}

export const authenticatedUser: User = {
  id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
  email: 'demo@example.com',
  full_name: 'کاربر آزمایشی',
  date_joined: '2026-11-30T23:18:22Z',
  wallet: walletSnapshot,
  plan: { code: 'free', name_fa: 'پلن رایگان', coin_allocation: 400 },
}

export const emptyMessages: ChatMessage[] = []

export const messageHistory: ChatMessage[] = [
  {
    id: 'm1',
    role: 'user',
    content: 'مالیات بر ارزش افزوده چیست؟',
    status: 'SUBMITTED',
    charged_coins: 0,
    warnings: [],
    limitations: [],
    created_at: '2026-11-30T10:01:00Z',
  },
  {
    id: 'm2',
    role: 'assistant',
    content: 'پاسخ آزمایشی با منبع [S1].',
    status: 'COMPLETED',
    status_fa: 'تکمیل‌شده',
    charged_coins: 100,
    warnings: ['بررسی مرجع رسمی'],
    limitations: [],
    sources: [
      {
        source_id: 'S1',
        record_id: 'r1',
        law_name: 'قانون مالیات بر ارزش افزوده',
        article_label: 'ماده ۱',
        article_number: '1',
        page_start: 1,
        page_end: 1,
        source_url: '',
        legal_status: 'active',
        requires_review: false,
        citation_label: 'S1',
      },
    ],
    created_at: '2026-11-30T10:01:05Z',
  },
]

export const malformedListPayload = { unexpected: true }
