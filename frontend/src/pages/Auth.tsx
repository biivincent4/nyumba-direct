import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { homeFor, useAuth } from '../auth'
import { ErrorNote } from '../components'

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const me = await login(username, password)
      navigate(from ?? homeFor(me), { replace: true })
    } catch {
      setError('Wrong username or password.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="container page narrow">
      <form className="card form" onSubmit={submit}>
        <h1>Sign in</h1>
        <ErrorNote error={error} />
        <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        <button className="btn full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="small muted center">New here? <Link to="/register">Create an account</Link></p>
      </form>
    </div>
  )
}

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [form, setForm] = useState({
    account_type: params.get('as') === 'landlord' ? 'landlord' : 'tenant',
    first_name: '', last_name: '', username: '', email: '', phone: '', password: '',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const me = await register(form)
      navigate(homeFor(me), { replace: true })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="container page narrow">
      <form className="card form" onSubmit={submit}>
        <h1>Create your account</h1>
        <div className="segmented">
          {(['tenant', 'landlord'] as const).map((t) => (
            <button type="button" key={t} className={form.account_type === t ? 'active' : ''} onClick={() => setForm({ ...form, account_type: t })}>
              {t === 'tenant' ? 'I’m looking for a home' : 'I have a property to rent'}
            </button>
          ))}
        </div>
        <ErrorNote error={error} />
        <div className="row2">
          <label>First name<input value={form.first_name} onChange={set('first_name')} required /></label>
          <label>Last name<input value={form.last_name} onChange={set('last_name')} /></label>
        </div>
        <label>Username<input value={form.username} onChange={set('username')} autoComplete="username" required /></label>
        <label>Email<input type="email" value={form.email} onChange={set('email')} required /></label>
        <label>Phone<input value={form.phone} onChange={set('phone')} placeholder="+2547…" />
          <span className="hint">Shared with the other side only after a visit is approved.</span>
        </label>
        <label>Password<input type="password" value={form.password} onChange={set('password')} autoComplete="new-password" minLength={8} required /></label>
        <button className="btn full" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
        <p className="small muted center">Already registered? <Link to="/login">Sign in</Link></p>
      </form>
    </div>
  )
}
