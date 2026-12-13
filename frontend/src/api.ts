// Thin client for the Django API. JWTs live in localStorage; a 401 triggers one refresh attempt.

export type PropertyType = 'apartment' | 'house' | 'bedsitter' | 'studio' | 'townhouse'
export type ListingStatus = 'draft' | 'pending_review' | 'changes_requested' | 'published' | 'rejected' | 'rented'
export type VisitStatus = 'pending' | 'approved' | 'declined' | 'cancelled' | 'completed'

export interface Me {
  id: number
  username: string
  email: string
  roles: { id: number; name: string }[]
  permissions: string[]
}

export interface PropertyImage { id: number; image: string; caption: string; order: number }

export interface AIFeedback {
  engine?: string
  score?: number
  verdict?: string
  summary?: string
  red_flags?: string[]
  suggestions?: string[]
}

export interface PropertyCard {
  id: number
  title: string
  property_type: PropertyType
  bedrooms: number
  bathrooms: number
  rent: string
  city: string
  neighborhood: string
  furnished: boolean
  amenities: string[]
  status: ListingStatus
  cover_image: string | null
  photo_count: number
  available_from: string | null
  pending_visits?: number
  ai_score?: number | null
  ai_verdict?: string
}

export interface Property extends Omit<PropertyCard, 'cover_image' | 'photo_count'> {
  description: string
  size_sqm: number | null
  deposit: string
  address: string | null
  pets_allowed: boolean
  images: PropertyImage[]
  landlord: { id: number; name: string }
  is_owner: boolean
  ai_score?: number | null
  ai_verdict?: string
  ai_feedback?: AIFeedback
  ai_reviewed_at?: string | null
  moderator_note?: string
  created_at: string
}

export interface Visit {
  id: number
  property: number
  property_title: string
  property_city: string
  tenant_name: string
  preferred_date: string
  alternative_date: string | null
  message: string
  status: VisitStatus
  scheduled_for: string | null
  landlord_response: string
  contact: { name: string; phone: string; email: string; address: string } | null
  created_at: string
}

export interface Page<T> { count: number; next: string | null; previous: string | null; results: T[] }

export interface SearchFilters {
  city: string | null
  neighborhood: string | null
  property_type: PropertyType | null
  min_bedrooms: number | null
  max_rent: number | null
  min_rent: number | null
  furnished: boolean | null
  pets_allowed: boolean | null
  amenities: string[]
  keywords: string[]
}

export interface Insights {
  metrics: {
    listings: Record<string, number>
    visits: { total: number; pending: number; approval_rate: number; by_status: Record<string, number> }
    users: { landlords: number; tenants: number }
    searches_last_30_days: number
    searches_with_no_results: number
    unmet_search_examples: string[]
    top_searched_places: string[]
    average_rent_by_city: Record<string, number>
  }
  insights?: { headline: string; observations: string[]; recommended_actions: string[] }
  engine?: string
}

export class ApiError extends Error {
  status: number
  data: unknown
  constructor(status: number, data: unknown) {
    super(errorMessage(data) || `Request failed (${status})`)
    this.status = status
    this.data = data
  }
}

/** Flatten DRF error bodies ({"field": ["msg"]}, {"detail": "msg"}, ["msg"]) into one readable line. */
function errorMessage(data: unknown): string {
  if (!data) return ''
  if (typeof data === 'string') return data
  if (Array.isArray(data)) return data.map(errorMessage).join(' ')
  if (typeof data === 'object') {
    return Object.entries(data as Record<string, unknown>)
      .map(([k, v]) => (k === 'detail' || k === 'non_field_errors' ? errorMessage(v) : `${k.replace(/_/g, ' ')}: ${errorMessage(v)}`))
      .join(' ')
  }
  return String(data)
}

const TOKENS = 'rental.tokens'

export const tokens = {
  get(): { access: string; refresh: string } | null {
    try {
      return JSON.parse(localStorage.getItem(TOKENS) ?? 'null')
    } catch {
      return null
    }
  },
  set(t: { access: string; refresh: string }) {
    localStorage.setItem(TOKENS, JSON.stringify(t))
  },
  clear() {
    localStorage.removeItem(TOKENS)
  },
}

let refreshing: Promise<boolean> | null = null

async function refreshAccess(): Promise<boolean> {
  const t = tokens.get()
  if (!t) return false
  refreshing ??= fetch('/api/auth/token/refresh/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: t.refresh }),
  })
    .then(async (r) => {
      if (!r.ok) {
        tokens.clear()
        return false
      }
      const { access } = await r.json()
      tokens.set({ ...t, access })
      return true
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers)
  const t = tokens.get()
  if (t) headers.set('Authorization', `Bearer ${t.access}`)
  let body = init.body
  if (init.json !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(init.json)
  }
  const res = await fetch(path, { ...init, headers, body })
  if (res.status === 401 && retry && t && (await refreshAccess())) return api<T>(path, init, false)
  if (res.status === 204) return undefined as T
  const data = res.headers.get('content-type')?.includes('json') ? await res.json() : await res.text()
  if (!res.ok) throw new ApiError(res.status, data)
  return data as T
}

export function qs(params: Record<string, string | number | boolean | null | undefined>) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const money = (v: string | number) =>
  new Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES', maximumFractionDigits: 0 }).format(Number(v))

export const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—'

export const TYPES: PropertyType[] = ['apartment', 'house', 'bedsitter', 'studio', 'townhouse']
export const AMENITIES = ['parking', 'wifi', 'borehole', 'security', 'gym', 'pool', 'balcony', 'garden', 'lift', 'generator', 'cctv']
