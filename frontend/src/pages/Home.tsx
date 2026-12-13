import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AMENITIES, TYPES, api, money, qs } from '../api'
import type { Page, PropertyCard as Card, SearchFilters } from '../api'
import { AIBadge, ErrorNote, PropertyCard, Spinner } from '../components'

const EXAMPLES = [
  '2 bedroom in Kilimani under 60k with parking',
  'furnished studio with wifi',
  'family house with a garden',
  'cheap bedsitter under 10k',
]

interface Filters {
  city: string
  property_type: string
  min_bedrooms: string
  max_rent: string
  furnished: string
  amenities: string[]
}
const EMPTY: Filters = { city: '', property_type: '', min_bedrooms: '', max_rent: '', furnished: '', amenities: [] }

function describe(f: SearchFilters) {
  const bits: string[] = []
  if (f.min_bedrooms) bits.push(`${f.min_bedrooms}+ bedrooms`)
  if (f.property_type) bits.push(f.property_type)
  if (f.neighborhood || f.city) bits.push(`in ${[f.neighborhood, f.city].filter(Boolean).join(', ')}`)
  if (f.min_rent) bits.push(`from ${money(f.min_rent)}`)
  if (f.max_rent) bits.push(`up to ${money(f.max_rent)}`)
  if (f.furnished) bits.push('furnished')
  if (f.pets_allowed) bits.push('pets allowed')
  if (f.amenities.length) bits.push(`with ${f.amenities.join(', ')}`)
  if (f.keywords.length) bits.push(`mentioning “${f.keywords.join(' ')}”`)
  return bits.join(' · ') || 'everything'
}

export default function HomePage() {
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState<Filters>(EMPTY)
  const [results, setResults] = useState<Card[]>([])
  const [count, setCount] = useState(0)
  const [ai, setAi] = useState<{ filters: SearchFilters; engine: string; relaxed: boolean } | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [cities, setCities] = useState<string[]>([])

  const browse = useCallback(async (f: Filters) => {
    setLoading(true)
    setError(null)
    setAi(null)
    try {
      const page = await api<Page<Card>>(
        '/api/properties/' + qs({ ...f, amenities: f.amenities.join(',') }),
      )
      setResults(page.results)
      setCount(page.count)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    browse(EMPTY)
    api<{ city: string }[]>('/api/properties/places/')
      .then((rows) => setCities([...new Set(rows.map((r) => r.city))]))
      .catch(() => {})
  }, [browse])

  async function aiSearch(e?: FormEvent, text = query) {
    e?.preventDefault()
    if (!text.trim()) return browse(filters)
    setQuery(text)
    setLoading(true)
    setError(null)
    try {
      const r = await api<{ filters: SearchFilters; engine: string; relaxed: boolean; results: Card[] }>(
        '/api/properties/search/',
        { method: 'POST', json: { query: text } },
      )
      setAi({ filters: r.filters, engine: r.engine, relaxed: r.relaxed })
      setResults(r.results)
      setCount(r.results.length)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  const set = (k: keyof Filters, v: string) => {
    const next = { ...filters, [k]: v }
    setFilters(next)
    browse(next)
  }
  const toggleAmenity = (a: string) => {
    const next = {
      ...filters,
      amenities: filters.amenities.includes(a) ? filters.amenities.filter((x) => x !== a) : [...filters.amenities, a],
    }
    setFilters(next)
    browse(next)
  }

  return (
    <>
      <section className="hero">
        <div className="container">
          <h1>Find your next home.<br />Straight from the landlord.</h1>
          <p className="lead">Every listing is checked by our AI before it goes live. No agents, no viewing fees. Book a site visit in two clicks.</p>
          <form className="search" onSubmit={aiSearch}>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Describe what you want, e.g. 2 bedroom in Kilimani under 60k with parking"
              aria-label="Describe the home you want"
            />
            <button className="btn" disabled={loading}>Search</button>
          </form>
          <div className="examples">
            {EXAMPLES.map((ex) => (
              <button key={ex} className="chip" onClick={() => aiSearch(undefined, ex)}>{ex}</button>
            ))}
          </div>
        </div>
      </section>

      <div className="container page layout-sidebar">
        <aside className="filters card">
          <h3>Filters</h3>
          <label>City
            <select value={filters.city} onChange={(e) => set('city', e.target.value)}>
              <option value="">Any</option>
              {cities.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label>Type
            <select value={filters.property_type} onChange={(e) => set('property_type', e.target.value)}>
              <option value="">Any</option>
              {TYPES.map((t) => <option key={t} value={t} className="cap">{t}</option>)}
            </select>
          </label>
          <label>Bedrooms
            <select value={filters.min_bedrooms} onChange={(e) => set('min_bedrooms', e.target.value)}>
              <option value="">Any</option>
              {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}+</option>)}
            </select>
          </label>
          <label>Max rent (KES)
            <input type="number" min={0} step={1000} value={filters.max_rent} onChange={(e) => set('max_rent', e.target.value)} placeholder="No limit" />
          </label>
          <label>Furnishing
            <select value={filters.furnished} onChange={(e) => set('furnished', e.target.value)}>
              <option value="">Any</option>
              <option value="true">Furnished</option>
              <option value="false">Unfurnished</option>
            </select>
          </label>
          <div className="label">Amenities</div>
          <div className="chips">
            {AMENITIES.map((a) => (
              <button key={a} type="button" className={`chip ${filters.amenities.includes(a) ? 'active' : ''}`} onClick={() => toggleAmenity(a)}>{a}</button>
            ))}
          </div>
          <button className="btn ghost sm full" onClick={() => { setFilters(EMPTY); setQuery(''); browse(EMPTY) }}>Clear all</button>
        </aside>

        <section>
          {ai && (
            <div className="ai-understood">
              <AIBadge engine={ai.engine} /> Showing <strong>{describe(ai.filters)}</strong>
              {ai.relaxed && <div className="small muted">No exact match for every preference, so some were relaxed.</div>}
            </div>
          )}
          <ErrorNote error={error} />
          <div className="results-head">
            <h2>{loading ? 'Searching…' : `${count} home${count === 1 ? '' : 's'} available`}</h2>
          </div>
          {loading ? <Spinner /> : results.length ? (
            <div className="grid">{results.map((p) => <PropertyCard key={p.id} p={p} />)}</div>
          ) : (
            <div className="empty card">
              <h3>No homes match yet</h3>
              <p className="muted">Try a wider budget or another area. New listings are added every day.</p>
            </div>
          )}
        </section>
      </div>
    </>
  )
}
