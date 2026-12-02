/** Persian message when neither randomUUID nor getRandomValues is available. */
export const UUID_UNAVAILABLE_FA =
  'امکان ایجاد شناسه امن درخواست در این مرورگر وجود ندارد. از اتصال امن (HTTPS) استفاده کنید یا مرورگر را به‌روزرسانی کنید.'

export class UuidGenerationError extends Error {
  constructor(message: string = UUID_UNAVAILABLE_FA) {
    super(message)
    this.name = 'UuidGenerationError'
  }
}

function bytesToUuidV4(bytes: Uint8Array): string {
  // RFC 4122 variant 1, version 4
  bytes[6] = (bytes[6]! & 0x0f) | 0x40
  bytes[8] = (bytes[8]! & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/**
 * UUID v4 for client message ids and idempotency keys.
 * Prefers `crypto.randomUUID` (secure contexts); falls back to `crypto.getRandomValues`
 * which remains available in many non-secure contexts. Never uses Math.random/Date.
 */
export function createUuidV4(
  /** Pass `null` only in tests to simulate a browser with no Web Crypto. */
  cryptoImpl: Crypto | null = globalThis.crypto ?? null,
): string {
  if (cryptoImpl && typeof cryptoImpl.randomUUID === 'function') {
    return cryptoImpl.randomUUID.call(cryptoImpl)
  }
  if (cryptoImpl && typeof cryptoImpl.getRandomValues === 'function') {
    const bytes = new Uint8Array(16)
    cryptoImpl.getRandomValues(bytes)
    return bytesToUuidV4(bytes)
  }
  throw new UuidGenerationError()
}
