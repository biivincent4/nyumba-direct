import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, money } from '../api'
import type { Property, Visit } from '../api'
import { useAuth } from '../auth'
import { AIReview, ErrorNote, Spinner, StatusBadge } from '../components'

/** <input type="datetime-local"> value for a Date, in local time. */
function localInput(d: Date) {
  const off = d.getTimezoneOffset() * 60000
  return new Date(d.getTime() - off).toISOString().slice(0, 16)
}

function VisitForm({ property, onDone }: { property: Property; onDone: (v: Visit) => void }) {
  const tomorrow = new Date(Date.now() + 86400000)
  tomorrow.setHours(10, 0, 0, 0)
  const [preferred, setPreferred] = useState(localInput(tomorrow))
  const [alt, setAlt] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const v = await api<Visit>('/api/visits/', {
        method: 'POST',
        json: {
          property: property.id,
          preferred_date: new Date(preferred).toISOString(),
          alternative_date: alt ? new Date(alt).toISOString() : null,
          message,
        },
      })
      onDone(v)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <ErrorNote error={error} />
      <label>Preferred date & time<input type="datetime-local" value={preferred} min={localInput(new Date())} onChange={(e) => setPreferred(e.target.value)} required /></label>
      <label>Alternative (optional)<input type="datetime-local" value={alt} min={localInput(new Date())} onChange={(e) => setAlt(e.target.value)} /></label>
      <label>Message to landlord<textarea rows={3} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Who is moving in, when you need to move, any questions…" /></label>
      <button className="btn full" disabled={busy}>{busy ? 'Sending…' : 'Request site visit'}</button>
      <p className="hint center">Free. The landlord confirms the time, then you both get each other’s contacts and the exact address.</p>
    </form>
  )
}

export default function PropertyPage() {
  const { id } = useParams()
  const { user, can } = useAuth()
  const location = useLocation()
  const [p, setP] = useState<Property | null>(null)
  const [photo, setPhoto] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState<Visit | null>(null)

  useEffect(() => {
    api<Property>(`/api/properties/${id}/`)
      .then(setP)
      .catch((e) => setError(e.status === 404 ? 'This listing is not available.' : e.message))
  }, [id])

  if (error) return <div className="container page"><ErrorNote error={error} /><Link to="/">Back to search</Link></div>
  if (!p) return <div className="container page"><Spinner /></div>

  const main = p.images[photo]
  return (
    <div className="container page">
      <Link to="/" className="small">← Back to search</Link>
      <div className="detail">
        <div>
          <div className="gallery">
            {main ? <img src={main.image} alt={main.caption || p.title} /> : <div className="no-img tall">No photos yet</div>}
            {main?.caption && <span className="pill">{main.caption}</span>}
          </div>
          {p.images.length > 1 && (
            <div className="thumbs">
              {p.images.map((img, i) => (
                <button key={img.id} className={i === photo ? 'active' : ''} onClick={() => setPhoto(i)}>
                  <img src={img.image} alt={img.caption} />
                </button>
              ))}
            </div>
          )}

          <h1 className="detail-title">{p.title}</h1>
          <div className="muted">{[p.neighborhood, p.city].filter(Boolean).join(', ')} · Listed by {p.landlord.name}</div>
          <div className="facts big">
            <span><strong>{p.bedrooms}</strong> bedrooms</span>
            <span><strong>{p.bathrooms}</strong> bathrooms</span>
            {p.size_sqm && <span><strong>{p.size_sqm}</strong> m²</span>}
            <span className="cap">{p.property_type}</span>
            <span>{p.furnished ? 'Furnished' : 'Unfurnished'}</span>
            <span>{p.pets_allowed ? 'Pets allowed' : 'No pets'}</span>
          </div>
          <h3>About this home</h3>
          <p className="prewrap">{p.description || 'No description yet.'}</p>
          {!!p.amenities.length && (
            <>
              <h3>Amenities</h3>
              <div className="chips">{p.amenities.map((a) => <span key={a} className="chip static">{a}</span>)}</div>
            </>
          )}
          {p.is_owner && <AIReview fb={p.ai_feedback} score={p.ai_score} />}
        </div>

        <aside className="card sticky">
          <div className="prop-price big">{money(p.rent)}<span className="muted small"> / month</span></div>
          <div className="muted small">Deposit {money(p.deposit)}{p.available_from && ` · Available ${new Date(p.available_from).toLocaleDateString()}`}</div>
          <div className="small">Address: {p.address ?? <span className="muted">shared after your visit is approved</span>}</div>
          {p.status !== 'published' && <div><StatusBadge status={p.status} /></div>}
          <hr />
          {p.is_owner ? (
            <Link className="btn full" to={`/landlord/${p.id}`}>Edit listing</Link>
          ) : sent ? (
            <div className="success">
              <strong>Visit requested.</strong> We’ll show the landlord’s answer on <Link to="/visits">My visits</Link>.
            </div>
          ) : !user ? (
            <>
              <p className="small">Sign in as a tenant to book a free site visit.</p>
              <Link className="btn full" to="/login" state={{ from: location.pathname }}>Sign in to request a visit</Link>
              <Link className="btn ghost full" to="/register">Create a free account</Link>
            </>
          ) : can('visits.request') && p.status === 'published' ? (
            <VisitForm property={p} onDone={setSent} />
          ) : (
            <p className="small muted">Visits can be requested from tenant accounts.</p>
          )}
        </aside>
      </div>
    </div>
  )
}
