import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, clearPendingQuestion, setAccessToken } from '../services/api'
import type { User } from '../types'

type AuthContextValue = {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (payload: { full_name: string; email: string; password: string; password_confirm: string }) => Promise<void>
  logout: () => Promise<void>
  refreshMe: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshMe = useCallback(async () => {
    try {
      const me = await api<User>('/api/v1/auth/me/')
      setUser(me)
    } catch {
      setUser(null)
      setAccessToken(null)
    }
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        const data = await api<{ access: string }>('/api/v1/auth/refresh/', {
          method: 'POST',
          json: {},
          auth: false,
        })
        setAccessToken(data.access)
        await refreshMe()
      } catch {
        setUser(null)
      } finally {
        setLoading(false)
      }
    })()
  }, [refreshMe])

  const login = useCallback(async (email: string, password: string) => {
    const data = await api<{ access: string; user: User }>('/api/v1/auth/login/', {
      method: 'POST',
      json: { email, password },
      auth: false,
    })
    setAccessToken(data.access)
    setUser(data.user)
  }, [])

  const register = useCallback(async (payload: {
    full_name: string; email: string; password: string; password_confirm: string
  }) => {
    const data = await api<{ access: string; user: User }>('/api/v1/auth/register/', {
      method: 'POST',
      json: payload,
      auth: false,
    })
    setAccessToken(data.access)
    setUser(data.user)
  }, [])

  const logout = useCallback(async () => {
    try {
      await api('/api/v1/auth/logout/', { method: 'POST', json: {} })
    } finally {
      setAccessToken(null)
      setUser(null)
      clearPendingQuestion()
    }
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshMe }),
    [user, loading, login, register, logout, refreshMe],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
