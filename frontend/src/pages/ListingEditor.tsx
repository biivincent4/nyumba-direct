import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AMENITIES, TYPES, api } from '../api'
import type { Property } from '../api'
import { AIBadge, AIReview, ErrorNote, Spinner, StatusBadge } from '../components'

type Form = {
  title: string
  description: string
  property_type: string
  bedrooms: number
  bathrooms: number
  size_sqm: string
  rent: string
  deposit: string
  city: string
  neighborhood: string
  address: string
  amenities: string[]
  furnished: boolean
  pets_allowed: boolean
  available_from: string
}

const BLANK: Form = {
  title: '', description: '', property_type: 'apartment', bedrooms: 1, bathrooms: 1, size_sqm: '', rent: '',
  deposit: '', city: '', neighborhood: '', address: '', amenities: [], furnished: false, pets_allowed: false,
  available_from: '',
}

const NEXT_STEP: Record<string, string> = {
  draft: 'Add photos, then submit. Our AI reviews the listing before it goes live.',
  changes_requested: 'Apply the suggestions below, then resubmit.',
  pending_review: 'A moderator is checking this listing. You will see the result here.',
  published: 'Live: tenants can find it and request visits. Edits are re-checked automatically.',
  rejected: 'This listing was rejected. Read the notes, fix the issues and resubmit.',
  rented: 'Marked as rented and hidden from search.',
}

export default function ListingEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [form, setForm] = useState<Form>(BLANK)
  const [prop, setProp] = useState<Property | null>(null)
  const [loading, setLoading] = useState(!!id)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [extraNotes, setExtraNotes] = useState('')
  const [aiEngine, setAiEngine] = useState<string>()
  const fileRef = useRef<HTMLInputElement>(null)

  function fill(p: Property) {
    setProp(p)
    setForm({
      title: p.title, description: p.description, property_type: p.property_type, bedrooms: p.bedrooms,
      bathrooms: p.bathrooms, size_sqm: p.size_sqm?.toString() ?? '', rent: p.rent, deposit: p.deposit,
      city: p.city, neighborhood: p.neighborhood, address: p.address ?? '', amenities: p.amenities,
      furnished: p.furnished, pets_allowed: p.pets_allowed, available_from: p.available_from ?? '',
    })
  }

  useEffect(() => {
    if (!id) return
    api<Property>(`/api/properties/${id}/`).then(fill).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [id])

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }))
  const payload = () => ({
    ...form,
    size_sqm: form.size_sqm || null,
    deposit: form.deposit || '0',
    available_from: form.available_from || null,
  })

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label)
    setError(null)
    setNotice(null)
    try {
      await fn()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  const save = (e?: FormEvent) => {
    e?.preventDefault()
    return run('save', async () => {
      if (prop) {
        fill(await api<Property>(`/api/properties/${prop.id}/`, { method: 'PATCH', json: payload() }))
        setNotice('Saved.')
      } else {
        const created = await api<Property>('/api/properties/', { method: 'POST', json: payload() })
        navigate(`/landlord/${created.id}`, { replace: true })
        fill(created)
        setNotice('Draft saved. Now add photos.')
      }
    })
  }

  const writeWithAI = () =>
    run('describe', async () => {
      const r = await api<{ title: string; description: string; engine: string }>('/api/properties/describe/', {
        method: 'POST',
        json: { ...payload(), notes: extraNotes },
      })
      setForm((f) => ({ ...f, title: f.title || r.title, description: r.description }))
      setAiEngine(r.engine)
    })

  const upload = (files: FileList | null) =>
    prop && files?.length &&
    run('upload', async () => {
      const fd = new FormData()
      Array.from(files).forEach((f) => fd.append('images', f))
      await api(`/api/properties/${prop.id}/images/`, { method: 'POST', body: fd })
      fill(await api<Property>(`/api/properties/${prop.id}/`))
      if (fileRef.current) fileRef.current.value = ''
    })

  const removePhoto = (imageId: number) =>
    prop &&
    run('photo', async () => {
      await api(`/api/properties/${prop.id}/images/${imageId}/`, { method: 'DELETE' })
      fill(await api<Property>(`/api/properties/${prop.id}/`))
    })

  const submit = () =>
    prop &&
    run('submit', async () => {
      await api(`/api/properties/${prop.id}/`, { method: 'PATCH', json: payload() })
      const p = await api<Property>(`/api/properties/${prop.id}/submit/`, { method: 'POST' })
      fill(p)
      setNotice(p.status === 'published' ? 'Approved by AI review and now live.' : null)
    })

  const setRented = (rented: boolean) =>
    prop && run('rented', async () => fill(await api<Property>(`/api/properties/${prop.id}/mark_rented/`, { method: 'POST', json: { rented } })))

  const remove = () =>
    prop && confirm('Delete this listing permanently? This cannot be undone.') &&
    run('delete', async () => {
      await api(`/api/properties/${prop.id}/`, { method: 'DELETE' })
      navigate('/landlord')
    })

  if (loading) return <div className="container page"><Spinner /></div>

  return (
    <div className="container page">
      <Link to="/landlord" className="small">← My properties</Link>
      <div className="page-head">
        <h1>{prop ? 'Manage listing' : 'Add a property'}</h1>
        {prop && <StatusBadge status={prop.status} />}
      </div>
      {prop && <p className="muted">{NEXT_STEP[prop.status]}</p>}
      <ErrorNote error={error} />
      {notice && <div className="success">{notice}</div>}
      {prop?.moderator_note && <div className="alert info"><strong>Moderator:</strong> {prop.moderator_note}</div>}
      {prop && <AIReview fb={prop.ai_feedback} score={prop.ai_score} />}

      <div className="editor">
        <form className="card form" onSubmit={save}>
          <h2>Details</h2>
          <div className="row3">
            <label>Type
              <select value={form.property_type} onChange={(e) => set('property_type', e.target.value)}>
                {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label>Bedrooms<input type="number" min={0} max={20} value={form.bedrooms} onChange={(e) => set('bedrooms', +e.target.value)} /></label>
            <label>Bathrooms<input type="number" min={0} max={20} value={form.bathrooms} onChange={(e) => set('bathrooms', +e.target.value)} /></label>
          </div>
          <div className="row3">
            <label>Rent / month (KES)<input type="number" min={0} step={500} value={form.rent} onChange={(e) => set('rent', e.target.value)} required /></label>
            <label>Deposit (KES)<input type="number" min={0} step={500} value={form.deposit} onChange={(e) => set('deposit', e.target.value)} /></label>
            <label>Size (m²)<input type="number" min={0} value={form.size_sqm} onChange={(e) => set('size_sqm', e.target.value)} /></label>
          </div>
          <div className="row3">
            <label>City<input value={form.city} onChange={(e) => set('city', e.target.value)} required placeholder="Nairobi" /></label>
            <label>Neighborhood<input value={form.neighborhood} onChange={(e) => set('neighborhood', e.target.value)} placeholder="Kilimani" /></label>
            <label>Available from<input type="date" value={form.available_from} onChange={(e) => set('available_from', e.target.value)} /></label>
          </div>
          <label>Exact address<input value={form.address} onChange={(e) => set('address', e.target.value)} placeholder="Building, street, house number" />
            <span className="hint">Hidden from the public. Tenants see it once you approve their visit.</span>
          </label>
          <div className="label">Amenities</div>
          <div className="chips">
            {AMENITIES.map((a) => (
              <button type="button" key={a} className={`chip ${form.amenities.includes(a) ? 'active' : ''}`}
                onClick={() => set('amenities', form.amenities.includes(a) ? form.amenities.filter((x) => x !== a) : [...form.amenities, a])}>{a}</button>
            ))}
          </div>
          <div className="checks">
            <label className="check"><input type="checkbox" checked={form.furnished} onChange={(e) => set('furnished', e.target.checked)} /> Furnished</label>
            <label className="check"><input type="checkbox" checked={form.pets_allowed} onChange={(e) => set('pets_allowed', e.target.checked)} /> Pets allowed</label>
          </div>

          <div className="ai-writer">
            <div className="ai-writer-head"><strong>✦ Let AI write it</strong> <AIBadge engine={aiEngine} /></div>
            <input value={extraNotes} onChange={(e) => setExtraNotes(e.target.value)} placeholder="Anything else worth mentioning? e.g. newly painted, 24h water, 5 min walk to the matatu stage" />
            <button type="button" className="btn ghost sm" onClick={writeWithAI} disabled={!!busy}>{busy === 'describe' ? 'Writing…' : 'Write title & description from these details'}</button>
          </div>
          <label>Title<input value={form.title} onChange={(e) => set('title', e.target.value)} required maxLength={150} /></label>
          <label>Description<textarea rows={7} value={form.description} onChange={(e) => set('description', e.target.value)} /></label>
          <button className="btn" disabled={!!busy}>{busy === 'save' ? 'Saving…' : prop ? 'Save changes' : 'Save draft & add photos'}</button>
        </form>

        <div className="side-col">
          <div className="card">
            <h2>Photos</h2>
            {!prop ? <p className="muted small">Save the draft first, then upload photos.</p> : (
              <>
                <div className="photo-grid">
                  {prop.images.map((img) => (
                    <div key={img.id} className="photo">
                      <img src={img.image} alt={img.caption} />
                      <button className="x" title="Remove photo" onClick={() => removePhoto(img.id)}>×</button>
                    </div>
                  ))}
                </div>
                <label className="upload">
                  <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => upload(e.target.files)} />
                  {busy === 'upload' ? 'Uploading…' : '+ Upload photos (JPG/PNG, up to 5 MB each)'}
                </label>
                <p className="hint">Real photos of the living room, bedrooms, kitchen and bathroom get approved fastest.</p>
              </>
            )}
          </div>
          {prop && (
            <div className="card">
              <h2>Publish</h2>
              {['draft', 'changes_requested', 'rejected'].includes(prop.status) && (
                <button className="btn full" onClick={submit} disabled={!!busy}>{busy === 'submit' ? 'AI is reviewing…' : 'Submit for AI review'}</button>
              )}
              {prop.status === 'published' && <button className="btn ghost full" onClick={() => setRented(true)} disabled={!!busy}>Mark as rented</button>}
              {prop.status === 'rented' && <button className="btn full" onClick={() => setRented(false)} disabled={!!busy}>Make available again</button>}
              <button className="btn danger ghost full" onClick={remove} disabled={!!busy}>Delete listing</button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
