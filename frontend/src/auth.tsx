import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { api, tokens } from './api'
import type { Me } from './api'

interface AuthState {
  user: Me | null
  loading: boolean
  can: (perm: string) => boolean
  login: (username: string, password: string) => Promise<Me>
  register: (data: Record<string, string>) => Promise<Me>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)

  const loadMe = useCallback(async () => {
    const me = await api<Me>('/api/auth/me/')
    setUser(me)
    return me
  }, [])

  useEffect(() => {
    if (!tokens.get()) {
      setLoading(false)
      return
    }
    loadMe()
      .catch(() => tokens.clear())
      .finally(() => setLoading(false))
  }, [loadMe])

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      can: (perm) => !!user?.permissions.includes(perm),
      async login(username, password) {
        const t = await api<{ access: string; refresh: string }>('/api/auth/token/', {
          method: 'POST',
          json: { username, password },
        })
        tokens.set(t)
        return loadMe()
      },
      async register(data) {
        const r = await api<{ user: Me; access: string; refresh: string }>('/api/auth/register/', {
          method: 'POST',
          json: data,
        })
        tokens.set({ access: r.access, refresh: r.refresh })
        setUser(r.user)
        return r.user
      },
      logout() {
        tokens.clear()
        setUser(null)
      },
    }),
    [user, loading, loadMe],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

/** Route guard: requires login, and optionally a permission. */
export function RequireAuth({ perm, children }: { perm?: string; children: ReactNode }) {
  const { user, loading, can } = useAuth()
  const location = useLocation()
  if (loading) return <div className="container page"><p className="muted">Loading…</p></div>
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (perm && !can(perm))
    return (
      <div className="container page">
        <div className="empty">
          <h2>Not available for your account</h2>
          <p className="muted">This page needs the “{perm}” permission.</p>
        </div>
      </div>
    )
  return <>{children}</>
}

/** Where a user lands after signing in, based on what they can do. */
export function homeFor(me: Me) {
  if (me.permissions.includes('properties.moderate')) return '/admin'
  if (me.permissions.includes('properties.create')) return '/landlord'
  return '/'
}
