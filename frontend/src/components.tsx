import { Link } from 'react-router-dom'
import { money } from './api'
import type { AIFeedback, ListingStatus, PropertyCard as Card, VisitStatus } from './api'

export const APP_NAME = 'Nyumba Direct'

const STATUS_LABEL: Record<string, string> = {
  draft: 'Draft',
  pending_review: 'In review',
  changes_requested: 'Needs changes',
  published: 'Live',
  rejected: 'Rejected',
  rented: 'Rented',
  pending: 'Pending',
  approved: 'Approved',
  declined: 'Declined',
  cancelled: 'Cancelled',
  completed: 'Completed',
}

export function StatusBadge({ status }: { status: ListingStatus | VisitStatus }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABEL[status] ?? status}</span>
}

export function PropertyCard({ p }: { p: Card }) {
  return (
    <Link to={`/properties/${p.id}`} className="card prop-card">
      <div className="prop-img">
        {p.cover_image ? <img src={p.cover_image} alt={p.title} loading="lazy" /> : <div className="no-img">No photo</div>}
        <span className="pill">{p.photo_count} photos</span>
      </div>
      <div className="prop-body">
        <div className="prop-price">{money(p.rent)}<span className="muted small"> / month</span></div>
        <h3>{p.title}</h3>
        <div className="muted small">{[p.neighborhood, p.city].filter(Boolean).join(', ')}</div>
        <div className="facts small">
          <span>{p.bedrooms} bd</span>
          <span>{p.bathrooms} ba</span>
          <span className="cap">{p.property_type}</span>
          {p.furnished && <span>Furnished</span>}
        </div>
      </div>
    </Link>
  )
}

export function AIBadge({ engine }: { engine?: string }) {
  if (!engine) return null
  return (
    <span className={`ai-badge ${engine === 'claude' ? 'on' : ''}`} title={engine === 'claude' ? 'Powered by Claude' : 'Claude not configured: built-in rules were used'}>
      ✦ {engine === 'claude' ? 'AI' : 'Rules'}
    </span>
  )
}

export function AIReview({ fb, score }: { fb?: AIFeedback; score?: number | null }) {
  if (!fb || !fb.verdict) return null
  const tone = fb.verdict === 'approve' ? 'good' : fb.verdict === 'reject' ? 'bad' : 'warn'
  return (
    <div className={`ai-review ${tone}`}>
      <div className="ai-review-head">
        <strong>AI listing review</strong> <AIBadge engine={fb.engine} />
        {score != null && <span className="score">Trust score {score}/100</span>}
      </div>
      {fb.summary && <p>{fb.summary}</p>}
      {!!fb.red_flags?.length && (
        <>
          <h4>Problems found</h4>
          <ul>{fb.red_flags.map((f) => <li key={f}>{f}</li>)}</ul>
        </>
      )}
      {!!fb.suggestions?.length && (
        <>
          <h4>How to fix it</h4>
          <ul>{fb.suggestions.map((s) => <li key={s}>{s}</li>)}</ul>
        </>
      )}
    </div>
  )
}

export function ErrorNote({ error }: { error: string | null }) {
  return error ? <div className="alert">{error}</div> : null
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return <p className="muted"><span className="spinner" /> {label}</p>
}
