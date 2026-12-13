import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, when } from '../api'
import type { Page, Visit } from '../api'
import { ErrorNote, Spinner, StatusBadge } from '../components'

export function ContactBox({ v }: { v: Visit }) {
  if (!v.contact) return null
  return (
    <div className="contact">
      <strong>{v.contact.name}</strong>
      {v.contact.phone && <a href={`tel:${v.contact.phone}`}>{v.contact.phone}</a>}
      {v.contact.email && <a href={`mailto:${v.contact.email}`}>{v.contact.email}</a>}
      {v.contact.address && <span>📍 {v.contact.address}</span>}
    </div>
  )
}

export default function VisitsPage() {
  const [visits, setVisits] = useState<Visit[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = () =>
    api<Page<Visit>>('/api/visits/?as=tenant').then((p) => setVisits(p.results)).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function cancel(id: number) {
    if (!confirm('Cancel this visit request?')) return
    try {
      await api(`/api/visits/${id}/cancel/`, { method: 'POST' })
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="container page">
      <h1>My site visits</h1>
      <ErrorNote error={error} />
      {!visits ? <Spinner /> : !visits.length ? (
        <div className="empty card">
          <h3>No visit requests yet</h3>
          <p className="muted">Find a home you like and request a free site visit.</p>
          <Link className="btn" to="/">Browse homes</Link>
        </div>
      ) : (
        <div className="list">
          {visits.map((v) => (
            <div key={v.id} className="card visit">
              <div className="visit-main">
                <Link to={`/properties/${v.property}`}><h3>{v.property_title}</h3></Link>
                <div className="muted small">{v.property_city} · requested {when(v.created_at)}</div>
                <div className="small">
                  {v.status === 'approved'
                    ? <>Confirmed for <strong>{when(v.scheduled_for)}</strong></>
                    : <>Preferred: {when(v.preferred_date)}{v.alternative_date && <> · Alternative: {when(v.alternative_date)}</>}</>}
                </div>
                {v.landlord_response && <p className="quote">Landlord: “{v.landlord_response}”</p>}
                <ContactBox v={v} />
              </div>
              <div className="visit-side">
                <StatusBadge status={v.status} />
                {(v.status === 'pending' || v.status === 'approved') && (
                  <button className="btn ghost sm" onClick={() => cancel(v.id)}>Cancel</button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
