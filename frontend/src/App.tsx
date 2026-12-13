import { BrowserRouter, Link, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { AuthProvider, RequireAuth, useAuth } from './auth'
import { APP_NAME } from './components'
import AdminPage from './pages/Admin'
import HomePage from './pages/Home'
import LandlordPage from './pages/Landlord'
import ListingEditor from './pages/ListingEditor'
import { LoginPage, RegisterPage } from './pages/Auth'
import PropertyPage from './pages/Property'
import VisitsPage from './pages/Visits'

function Nav() {
  const { user, can, logout } = useAuth()
  const navigate = useNavigate()
  return (
    <header className="nav">
      <div className="container nav-inner">
        <Link to="/" className="brand">
          <span className="brand-mark">⌂</span> {APP_NAME}
        </Link>
        <nav className="nav-links">
          <NavLink to="/" end>Find a home</NavLink>
          {can('visits.request') && <NavLink to="/visits">My visits</NavLink>}
          {can('properties.create') && <NavLink to="/landlord">My properties</NavLink>}
          {can('properties.moderate') && <NavLink to="/admin">Operations</NavLink>}
        </nav>
        <div className="nav-user">
          {user ? (
            <>
              <span className="muted small">
                {user.username} · {user.roles.map((r) => r.name).join(', ')}
              </span>
              <button className="btn ghost sm" onClick={() => { logout(); navigate('/') }}>Sign out</button>
            </>
          ) : (
            <>
              <Link className="btn ghost sm" to="/login">Sign in</Link>
              <Link className="btn sm" to="/register?as=landlord">List your property</Link>
            </>
          )}
        </div>
      </div>
    </header>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Nav />
        <main>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/properties/:id" element={<PropertyPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/visits" element={<RequireAuth perm="visits.request"><VisitsPage /></RequireAuth>} />
            <Route path="/landlord" element={<RequireAuth perm="properties.create"><LandlordPage /></RequireAuth>} />
            <Route path="/landlord/new" element={<RequireAuth perm="properties.create"><ListingEditor /></RequireAuth>} />
            <Route path="/landlord/:id" element={<RequireAuth perm="properties.create"><ListingEditor /></RequireAuth>} />
            <Route path="/admin" element={<RequireAuth perm="properties.moderate"><AdminPage /></RequireAuth>} />
            <Route path="*" element={<div className="container page empty"><h2>Page not found</h2><Link to="/">Go home</Link></div>} />
          </Routes>
        </main>
        <footer className="footer">
          <div className="container small muted">
            {APP_NAME}: rent directly from verified landlords. No agents, no viewing fees.
          </div>
        </footer>
      </AuthProvider>
    </BrowserRouter>
  )
}
