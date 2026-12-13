import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, money } from '../api'
import type { Insights, Property } from '../api'
import { AIBadge, AIReview, ErrorNote, Spinner } from '../components'

function Stat({ label, value, tone }: { label: string; value: number | string; tone?: string }) {
  return (
    <div className={`stat card ${tone ?? ''}`}>
      <div className="stat-value">{value}</div>
      <div className="muted small">{label}</div>
    </div>
  )
}

function InsightsPanel() {
  const [data, setData] = useState<Insights | null>(null)
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api<Insights>('/api/insights/').then(setData).catch((e) => setError(e.message))
  }, [])

  async function analyse() {
    setThinking(true)
    setError(null)
    try {
      setData(await api<Insights>('/api/insights/?ai=1'))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setThinking(false)
    }
  }

  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />
  const m = data.metrics
  return (
    <>
      <div className="stats">
        <Stat label="Live listings" value={m.listings.published} tone="good" />
        <Stat label="Awaiting moderation" value={m.listings.pending_review} tone={m.listings.pending_review ? 'warn' : ''} />
        <Stat label="Need landlord fixes" value={m.listings.awaiting_landlord_fixes} />
        <Stat label="Pending visit requests" value={m.visits.pending} tone={m.visits.pending ? 'warn' : ''} />
        <Stat label="Visit approval rate" value={`${m.visits.approval_rate}%`} />
        <Stat label="Landlords / tenants" value={`${m.users.landlords} / ${m.users.tenants}`} />
        <Stat label="Searches (30 days)" value={m.searches_last_30_days} />
        <Stat label="Searches with no results" value={m.searches_with_no_results} tone={m.searches_with_no_results ? 'bad' : ''} />
      </div>

      <div className="card insights">
        <div className="page-head">
          <h2>✦ AI business advisor</h2>
          <button className="btn" onClick={analyse} disabled={thinking}>{thinking ? 'Analysing…' : data.insights ? 'Refresh analysis' : 'Analyse the business'}</button>
        </div>
        <ErrorNote error={error} />
        {data.insights ? (
          <>
            <h3>{data.insights.headline} <AIBadge engine={data.engine} /></h3>
            <div className="row2">
              <div><h4>What’s happening</h4><ul>{data.insights.observations.map((o) => <li key={o}>{o}</li>)}</ul></div>
              <div><h4>Do this week</h4><ol>{data.insights.recommended_actions.map((a) => <li key={a}>{a}</li>)}</ol></div>
            </div>
          </>
        ) : <p className="muted">The AI reads listings, visit activity and what tenants search for, then tells you what to do next.</p>}
        {!!m.unmet_search_examples.length && (
          <>
            <h4>Recent searches that found nothing (demand you are missing)</h4>
            <div className="chips">{m.unmet_search_examples.map((q) => <span key={q} className="chip static">{q}</span>)}</div>
          </>
        )}
        {!!Object.keys(m.average_rent_by_city).length && (
          <p className="small muted">Average rent: {Object.entries(m.average_rent_by_city).map(([c, v]) => `${c} ${money(v)}`).join(' · ')}</p>
        )}
      </div>
    </>
  )
}

function ReviewQueue() {
  const [queue, setQueue] = useState<Property[] | null>(null)
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [error, setError] = useState<string | null>(null)

  const load = () => api<Property[]>('/api/properties/review_queue/').then(setQueue).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function decide(p: Property, action: string) {
    try {
      await api(`/api/properties/${p.id}/moderate/`, { method: 'POST', json: { action, note: notes[p.id] ?? '' } })
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (!queue) return <Spinner />
  return (
    <>
      <ErrorNote error={error} />
      {!queue.length ? <div className="empty card"><h3>Queue is clear</h3><p className="muted">The AI auto-publishes listings it trusts and sends fixable ones back to landlords. Only suspicious listings land here.</p></div> : (
        <div className="list">
          {queue.map((p) => (
            <div key={p.id} className="card review-item">
              <div className="review-photos">
                {p.images.slice(0, 3).map((i) => <img key={i.id} src={i.image} alt={i.caption} />)}
                {!p.images.length && <div className="no-img">No photos</div>}
              </div>
              <div className="review-body">
                <h3><Link to={`/properties/${p.id}`}>{p.title}</Link></h3>
                <div className="muted small">{p.landlord.name} · {[p.neighborhood, p.city].filter(Boolean).join(', ')} · {money(p.rent)}/mo · deposit {money(p.deposit)}</div>
                <p className="small clamp">{p.description}</p>
                <AIReview fb={p.ai_feedback} score={p.ai_score} />
                <div className="respond">
                  <input placeholder="Note to landlord (optional)" value={notes[p.id] ?? ''} onChange={(e) => setNotes({ ...notes, [p.id]: e.target.value })} />
                  <button className="btn sm" onClick={() => decide(p, 'approve')}>Approve & publish</button>
                  <button className="btn ghost sm" onClick={() => decide(p, 'request_changes')}>Request changes</button>
                  <button className="btn danger sm" onClick={() => decide(p, 'reject')}>Reject</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  )
}

export default function AdminPage() {
  const [tab, setTab] = useState<'overview' | 'queue'>('overview')
  return (
    <div className="container page">
      <h1>Operations</h1>
      <div className="tabs">
        <button className={tab === 'overview' ? 'active' : ''} onClick={() => setTab('overview')}>Overview & AI insights</button>
        <button className={tab === 'queue' ? 'active' : ''} onClick={() => setTab('queue')}>Moderation queue</button>
      </div>
      {tab === 'overview' ? <InsightsPanel /> : <ReviewQueue />}
    </div>
  )
}
