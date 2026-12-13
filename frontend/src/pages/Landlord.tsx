import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, money, when } from '../api'
import type { Page, PropertyCard, Visit } from '../api'
import { ErrorNote, Spinner, StatusBadge } from '../components'
import { ContactBox } from './Visits'

function VisitInbox({ onChange }: { onChange: () => void }) {
  const [visits, setVisits] = useState<Visit[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notes, setNotes] = useState<Record<number, string>>({})

  const load = () =>
    api<Page<Visit>>('/api/visits/?as=landlord').then((p) => setVisits(p.results)).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function act(v: Visit, path: string, body?: unknown) {
    setError(null)
    try {
      await api(`/api/visits/${v.id}/${path}/`, { method: 'POST', json: body ?? {} })
      load()
      onChange()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (!visits) return <Spinner />
  const pending = visits.filter((v) => v.status === 'pending')
  const others = visits.filter((v) => v.status !== 'pending')
  return (
    <>
      <ErrorNote error={error} />
      {!visits.length && <p className="muted">No visit requests yet. They appear here when tenants book a viewing.</p>}
      <div className="list">
        {[...pending, ...others].map((v) => (
          <div key={v.id} className={`card visit ${v.status === 'pending' ? 'highlight' : ''}`}>
            <div className="visit-main">
              <h3>{v.tenant_name} → {v.property_title}</h3>
              <div className="small">
                {v.status === 'approved' || v.status === 'completed'
                  ? <>Scheduled: <strong>{when(v.scheduled_for)}</strong></>
                  : <>Preferred: <strong>{when(v.preferred_date)}</strong>{v.alternative_date && <> · Alt: {when(v.alternative_date)}</>}</>}
              </div>
              {v.message && <p className="quote">“{v.message}”</p>}
              <ContactBox v={v} />
              {v.status === 'pending' && (
                <div className="respond">
                  <input placeholder="Optional note to the tenant" value={notes[v.id] ?? ''} onChange={(e) => setNotes({ ...notes, [v.id]: e.target.value })} />
                  <button className="btn sm" onClick={() => act(v, 'respond', { action: 'approve', response: notes[v.id] ?? '' })}>Approve preferred time</button>
                  {v.alternative_date && (
                    <button className="btn ghost sm" onClick={() => act(v, 'respond', { action: 'approve', scheduled_for: v.alternative_date, response: notes[v.id] ?? '' })}>Approve alternative</button>
                  )}
                  <button className="btn danger sm" onClick={() => act(v, 'respond', { action: 'decline', response: notes[v.id] ?? '' })}>Decline</button>
                </div>
              )}
            </div>
            <div className="visit-side">
              <StatusBadge status={v.status} />
              {v.status === 'approved' && <button className="btn ghost sm" onClick={() => act(v, 'complete')}>Mark visited</button>}
            </div>
          </div>
        ))}
      </div>
    </>
  )
}

export default function LandlordPage() {
  const [props, setProps] = useState<PropertyCard[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'listings' | 'visits'>('listings')

  const loadProps = () => api<PropertyCard[]>('/api/properties/mine/').then(setProps).catch((e) => setError(e.message))
  useEffect(() => { loadProps() }, [])

  const pendingVisits = props?.reduce((n, p) => n + (p.pending_visits ?? 0), 0) ?? 0
  return (
    <div className="container page">
      <div className="page-head">
        <h1>My properties</h1>
        <Link className="btn" to="/landlord/new">+ Add a property</Link>
      </div>
      <div className="tabs">
        <button className={tab === 'listings' ? 'active' : ''} onClick={() => setTab('listings')}>Listings {props && `(${props.length})`}</button>
        <button className={tab === 'visits' ? 'active' : ''} onClick={() => setTab('visits')}>
          Visit requests {pendingVisits > 0 && <span className="count">{pendingVisits}</span>}
        </button>
      </div>
      <ErrorNote error={error} />
      {tab === 'visits' ? <VisitInbox onChange={loadProps} /> : !props ? <Spinner /> : !props.length ? (
        <div className="empty card">
          <h3>List your first property</h3>
          <p className="muted">Add details and photos. Our AI checks it and publishes it, usually within seconds.</p>
          <Link className="btn" to="/landlord/new">Add a property</Link>
        </div>
      ) : (
        <div className="table-wrap card">
          <table>
            <thead><tr><th></th><th>Property</th><th>Rent</th><th>Status</th><th>AI score</th><th>Visits</th><th></th></tr></thead>
            <tbody>
              {props.map((p) => (
                <tr key={p.id}>
                  <td className="thumb-cell">{p.cover_image ? <img src={p.cover_image} alt="" /> : <div className="no-img" />}</td>
                  <td><strong>{p.title}</strong><div className="muted small">{[p.neighborhood, p.city].filter(Boolean).join(', ')}</div></td>
                  <td>{money(p.rent)}</td>
                  <td><StatusBadge status={p.status} /></td>
                  <td>{p.ai_score ?? '—'}</td>
                  <td>{p.pending_visits ? <span className="count">{p.pending_visits} new</span> : '—'}</td>
                  <td className="actions">
                    <Link className="btn ghost sm" to={`/landlord/${p.id}`}>Manage</Link>
                    {p.status === 'published' && <Link className="btn ghost sm" to={`/properties/${p.id}`}>View</Link>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
