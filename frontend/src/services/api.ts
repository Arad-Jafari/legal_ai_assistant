import type { PaginatedResponse, ResultsEnvelope } from '../types'

export type ApiError = { code: string; message: string; details?: Record<string, unknown> }

export type ListFetchResult<T> = {
  items: T[]
  /** Present when the backend returned a DRF page object (count/next/previous/results). */
  page?: PaginatedResponse<T>
}

const PENDING_KEY = 'batax_pending_question'
let accessToken: string | null = null
let refreshPromise: Promise<string | null> | null = null

function asApiError(code: string, message: string, details?: Record<string, unknown>): ApiError {
  return { code, message, details }
}

export function isPaginatedResponse<T>(value: unknown): value is PaginatedResponse<T> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false
  const obj = value as Record<string, unknown>
  return Array.isArray(obj.results) && 'count' in obj
}

export function isResultsEnvelope<T>(value: unknown): value is ResultsEnvelope<T> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false
  return Array.isArray((value as ResultsEnvelope<T>).results)
}

/**
 * Normalize list endpoints that may return either a bare array or a `{ results: T[] }`
 * / DRF paginated object. Throws ApiError on malformed payloads — does not hide contract bugs.
 */
export function extractListResults<T>(data: unknown, label: string): ListFetchResult<T> {
  if (Array.isArray(data)) {
    return { items: data as T[] }
  }
  if (isPaginatedResponse<T>(data)) {
    return { items: data.results, page: data }
  }
  if (isResultsEnvelope<T>(data)) {
    return { items: data.results }
  }
  throw asApiError(
    'INVALID_RESPONSE',
    `پاسخ سرور برای ${label} معتبر نیست.`,
    { expected: 'array | { results: array } | paginated', received_type: typeof data },
  )
}

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function getAccessToken() {
  return accessToken
}

export function savePendingQuestion(question: string) {
  sessionStorage.setItem(PENDING_KEY, question)
}

export function loadPendingQuestion() {
  return sessionStorage.getItem(PENDING_KEY)
}

export function clearPendingQuestion() {
  sessionStorage.removeItem(PENDING_KEY)
}

async function fetchApi(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(input, init)
  } catch (error) {
    const timedOut = error instanceof Error && error.name === 'AbortError'
    throw asApiError(
      timedOut ? 'REQUEST_TIMEOUT' : 'NETWORK_ERROR',
      timedOut
        ? 'زمان انتظار برای پاسخ به پایان رسید. می‌توانید دوباره تلاش کنید.'
        : 'ارتباط با سرور برقرار نشد. اتصال را بررسی کنید و دوباره تلاش کنید.',
    )
  }
}

function getCookie(name: string) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : null
}

async function ensureCsrf() {
  await fetchApi('/api/v1/auth/csrf/', { credentials: 'include' })
}

async function refreshAccess(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      await ensureCsrf()
      const csrf = getCookie('csrftoken')
      const res = await fetchApi('/api/v1/auth/refresh/', {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          ...(csrf ? { 'X-CSRFToken': csrf } : {}),
        },
        body: JSON.stringify({}),
      })
      if (!res.ok) {
        accessToken = null
        return null
      }
      const data = await res.json()
      accessToken = data.access
      return accessToken
    })().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

export async function api<T>(
  path: string,
  options: RequestInit & { json?: unknown; auth?: boolean; retry?: boolean } = {},
): Promise<T> {
  const { json, auth = true, retry = true, headers, ...rest } = options
  const finalHeaders = new Headers(headers)
  if (json !== undefined) finalHeaders.set('Content-Type', 'application/json')
  if (auth && accessToken) finalHeaders.set('Authorization', `Bearer ${accessToken}`)
  if (rest.method && rest.method !== 'GET') {
    await ensureCsrf()
    const csrf = getCookie('csrftoken')
    if (csrf) finalHeaders.set('X-CSRFToken', csrf)
  }
  const res = await fetchApi(path, {
    ...rest,
    credentials: 'include',
    headers: finalHeaders,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
  if (res.status === 401 && auth && retry) {
    const token = await refreshAccess()
    if (token) return api<T>(path, { ...options, retry: false })
  }
  const text = await res.text()
  let data: unknown
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    throw asApiError('INVALID_RESPONSE', 'پاسخ سرور قابل پردازش نبود. لطفاً دوباره تلاش کنید.')
  }
  if (!res.ok) {
    throw (data || {
      code: 'ERROR',
      message: 'ارتباط با سرور برقرار نشد. دوباره تلاش کنید.',
    }) as ApiError
  }
  return data as T
}

/** GET a list endpoint and unwrap DRF pagination / `{ results }` envelopes. */
export async function apiList<T>(
  path: string,
  options: RequestInit & { json?: unknown; auth?: boolean; retry?: boolean; label?: string } = {},
): Promise<ListFetchResult<T>> {
  const { label = path, ...rest } = options
  const data = await api<unknown>(path, rest)
  return extractListResults<T>(data, label)
}
