import { useEffect, useRef, useState } from 'react'
import Home from './components/Home'
import Notes from './components/Notes'
import Footer from './components/Footer'
import PredictForm from './components/PredictForm'
import ResultView from './components/ResultView'
import OutlookPage from './components/OutlookPage'
import AccountPage from './components/AccountPage'
import SavedPage from './components/SavedPage'
import ComparePage from './components/ComparePage'
import PremiumPage from './components/PremiumPage'
import AdminPage from './components/AdminPage'
import { Logo } from './components/ui'
import { getMeta, getMe, logout, createPrediction, getPrediction, savePrediction, downloadReport, initials } from './api'

// Routes live in the URL hash (#/predict, #/notes/mrt) so links, reloads and the back button work
// without server-side routing.
function parseHash() {
  const [page = '', id] = window.location.hash.replace(/^#\/?/, '').split('/')
  return { page: page || 'home', id }
}

function useRoute() {
  const [route, setRoute] = useState(parseHash)
  useEffect(() => {
    const on = () => { setRoute(parseHash()); window.scrollTo({ top: 0 }) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  const go = (page) => { window.location.hash = `#/${page === 'home' ? '' : page}` }
  return [route, go]
}

const LINKS = [
  ['predict', 'Predict', 'var(--sun)'],
  ['result', 'Your prediction', 'var(--blue)'],
  ['outlook', 'Future outlook', 'var(--coral)'],
  ['saved', 'Saved', 'var(--blush)'],
  ['compare', 'Compare', 'var(--lilac)'],
  ['notes', 'Notes', 'var(--mint)'],
]

function AccountMenu({ user, page, onLogout }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])
  useEffect(() => setOpen(false), [page])

  if (!user) {
    return (
      <div className="acct">
        <a className="pill sm line" href="#/account">Log in</a>
        <a className="pill sm dark" href="#/account/new">Create account</a>
      </div>
    )
  }
  const badge = user.role === 'admin' ? 'Admin' : user.premium ? 'Premium' : 'Free'
  return (
    <div className="acct" ref={box}>
      <span className={`badge ${user.role === 'admin' ? 'b-admin' : user.premium ? 'b-prem' : ''}`}>{badge}</span>
      <button className="avatar" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={`Account menu for ${user.name}`}>
        {initials(user.name)}
      </button>
      {open && (
        <div className="menu" role="menu">
          <p className="menu-who"><b>{user.name}</b><span>{user.email}</span></p>
          <a role="menuitem" href="#/account">Account</a>
          <a role="menuitem" href="#/saved">Saved predictions</a>
          <a role="menuitem" href="#/premium">{user.plan === 'premium' ? 'Subscription' : 'Get Premium'}</a>
          {user.role === 'admin' && <a role="menuitem" href="#/admin">Admin</a>}
          <button role="menuitem" onClick={onLogout}>Log out</button>
        </div>
      )}
    </div>
  )
}

function Nav({ page, hasResult, user, onLogout }) {
  const links = user?.role === 'admin' ? [...LINKS, ['admin', 'Admin', 'var(--ink)']] : LINKS
  return (
    <nav className="nav" aria-label="Main">
      <Logo />
      <div className="links">
        {links.map(([id, label, color]) => {
          const off = id === 'result' && !hasResult
          return (
            <a key={id} className="nl" href={off ? undefined : `#/${id}`} aria-current={page === id ? 'page' : undefined}
              aria-disabled={off || undefined} title={off ? 'Predict a flat first' : undefined}>
              <i style={{ background: color }} />{label}
            </a>
          )
        })}
      </div>
      <AccountMenu user={user} page={page} onLogout={onLogout} />
    </nav>
  )
}

export default function App() {
  const [meta, setMeta] = useState(null)
  const [metaErr, setMetaErr] = useState(null)
  const [user, setUser] = useState(undefined) // undefined while checking the session
  const [route, go] = useRoute()
  const [form, setForm] = useState(null)
  const [prefill, setPrefill] = useState(null)
  const [payload, setPayload] = useState(null)
  const [result, setResult] = useState(null)
  const [scenario, setScenario] = useState('baseline')
  const [horizon, setHorizon] = useState(3)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [after, setAfter] = useState(null) // what to finish once the user has logged in
  const [compareIds, setCompareIds] = useState([])
  const seq = useRef(0)
  const plan = user?.premium ? 'premium' : 'free'
  const lastPlan = useRef(plan)

  useEffect(() => { getMeta().then(setMeta).catch((e) => setMetaErr(e.message)) }, [])
  useEffect(() => { getMe().then((r) => setUser(r.user)).catch(() => setUser(null)) }, [])
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 5000)
    return () => clearTimeout(t)
  }, [notice])

  // One request path for a new flat, a new scenario or a plan change. Replies to older requests are dropped.
  const run = async (p, sc, nextPage) => {
    const id = ++seq.current
    setBusy(true); setError(null)
    try {
      const r = await createPrediction({ ...p, scenario: sc })
      if (id !== seq.current) return
      setResult(r)
      // keep the chosen year if this result has it, otherwise show the furthest year it does have
      if (!r.future[0].horizons.some((h) => h.years === horizon && h.available)) setHorizon(Math.max(...r.future[0].horizons.filter((h) => h.available).map((h) => h.years)))
      if (nextPage) go(nextPage)
    } catch (e) {
      if (id !== seq.current) return
      setError({ message: e.message, field: e.field, code: e.code })
      if (nextPage) go('predict')
    } finally {
      if (id === seq.current) setBusy(false)
    }
  }

  // When the plan changes (log in, log out, subscribe, cancel), predict the current flat again for that plan.
  useEffect(() => {
    if (user === undefined || lastPlan.current === plan) return
    lastPlan.current = plan
    const sc = plan === 'premium' ? scenario : 'baseline'
    if (plan !== 'premium') { setScenario('baseline'); if (horizon > 3) setHorizon(3) }
    if (payload && !result?.saved_at) run(payload, sc)
    // a saved prediction keeps its figures; reloading it adds the Premium parts if it was made on the Free plan
    else if (result?.saved_at && plan === 'premium') getPrediction(result.prediction_id).then(setResult).catch(() => {})
  }, [plan, user]) // eslint-disable-line react-hooks/exhaustive-deps

  const submit = ({ payload: p, form: f }) => { setForm(f); setPrefill(null); setPayload(p); setScenario('baseline'); run(p, 'baseline', 'result') }
  const pickScenario = (sc) => { setScenario(sc); if (payload) run(payload, sc) }
  const lookup = (address) => { setForm(null); setPrefill(address); go('predict') }
  const upgrade = () => go('premium')

  const doSave = async (id) => {
    try {
      const r = await savePrediction(id)
      setResult((cur) => (cur && cur.prediction_id === id ? { ...cur, saved_at: r.saved_at } : cur))
      setNotice(r.already_saved ? 'This prediction is already saved.' : 'Prediction saved. Find it under Saved.')
    } catch (e) {
      setNotice(e.message)
    }
  }
  const onSave = () => {
    if (!result) return
    if (!user) { setAfter({ save: result.prediction_id }); go('account'); return }
    doSave(result.prediction_id)
  }
  const onReport = async () => {
    if (!user?.premium) { setAfter({ page: 'result' }); go(user ? 'premium' : 'account'); return }
    try { await downloadReport(result.prediction_id) } catch (e) { setNotice(e.message) }
  }

  const onAuthed = async (u, claimed = 0) => {
    const a = after
    // when finishing a save, keep the prediction the user asked to save rather than predicting it again
    if (a?.save) lastPlan.current = u.premium ? 'premium' : 'free'
    setUser(u)
    setAfter(null)
    if (a?.save) { await doSave(a.save); go('result') } else {
      if (claimed) setNotice(`${claimed} earlier ${claimed === 1 ? 'prediction is' : 'predictions are'} now in your account.`)
      go(a?.page || 'home')
    }
  }
  const onLogout = async () => {
    await logout().catch(() => {})
    setUser(null); setNotice('You are logged out.')
    if (result?.saved_at) { setResult(null); setPayload(null) } // a saved prediction belongs to the account
    if (['saved', 'admin', 'account'].includes(route.page)) go('home')
  }

  const openSaved = async (id) => {
    try {
      const snap = await getPrediction(id)
      const { scenario: sc = 'baseline', ...p } = snap.request
      seq.current++ // ignore any prediction still in flight
      setResult(snap); setPayload(p); setScenario(sc); setForm(null); setPrefill(p.address); setBusy(false)
      go('result')
    } catch (e) {
      setNotice(e.message)
    }
  }
  const compareSelected = (ids) => { setCompareIds(ids); go('compare/saved') }

  if (metaErr) return <main className="h-wrap" style={{ paddingTop: 40 }}><p className="err" role="alert">{metaErr}</p></main>
  if (!meta || user === undefined) return <main className="h-wrap" style={{ paddingTop: 40 }}><span className="loading" /> Loading</main>

  const page = route.page === 'result' && !result ? 'predict' : route.page
  return (
    <>
      <Nav page={page} hasResult={!!result} user={user} onLogout={onLogout} />
      {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice(null)} aria-label="Dismiss">×</button></div>}
      <main>
        {page === 'home' && <Home meta={meta} onLookup={lookup} />}
        {page === 'predict' && (
          <PredictForm key={prefill ? `prefill-${prefill}` : form ? 'edit' : 'new'} meta={meta} initial={form} prefill={prefill}
            busy={busy} error={error} onSubmit={submit} />
        )}
        {page === 'result' && (
          <ResultView result={result} plan={plan} user={user} horizon={horizon} setHorizon={setHorizon}
            onEdit={() => go('predict')} onRepredict={() => payload && run(payload, scenario)} onOutlook={() => go('outlook')} onUpgrade={upgrade} onSave={onSave} onReport={onReport} />
        )}
        {page === 'outlook' && (
          <OutlookPage result={result} plan={plan} horizon={horizon} setHorizon={setHorizon} scenario={scenario}
            setScenario={pickScenario} busy={busy} onStart={() => go('predict')} onUpgrade={upgrade} />
        )}
        {page === 'account' && (
          <AccountPage user={user} mode={route.id === 'new' ? 'register' : 'login'} pending={after} onAuthed={onAuthed}
            onChanged={setUser} onLogout={onLogout} />
        )}
        {page === 'saved' && <SavedPage user={user} onOpen={openSaved} onCompare={compareSelected} onUpgrade={upgrade} />}
        {page === 'compare' && <ComparePage user={user} meta={meta} tab={route.id === 'saved' ? 'saved' : 'towns'} ids={compareIds} onUpgrade={upgrade} />}
        {page === 'premium' && (
          <PremiumPage user={user} meta={meta} onChanged={(u) => { setUser(u); if (u.premium && after?.page) { const p = after.page; setAfter(null); go(p) } }} />
        )}
        {page === 'admin' && <AdminPage user={user} onChanged={setUser} />}
        {page === 'notes' && <Notes id={route.id} />}
      </main>
      <Footer today={meta.today.label} />
    </>
  )
}
