import { useEffect, useRef, useState } from 'react'
import Home from './components/Home'
import FeaturesPage from './components/FeaturesPage'
import Dashboard from './components/Dashboard'
import Notes from './components/Notes'
import Footer from './components/Footer'
import PredictForm from './components/PredictForm'
import ResultView from './components/ResultView'
import OutlookPage from './components/OutlookPage'
import AccountPage from './components/AccountPage'
import { LoginPage, SignupPage, ForgotPage, TermsPage } from './components/AuthPages'
import SavedPage from './components/SavedPage'
import PropertiesPage from './components/PropertiesPage'
import PropertyPage from './components/PropertyPage'
import ComparePage from './components/ComparePage'
import PremiumPage from './components/PremiumPage'
import AdminPage from './components/AdminPage'
import { Logo } from './components/ui'
import { getMeta, getMe, logout, createPrediction, getPrediction, savePrediction, addProperty, downloadReport, initials, titleCase } from './api'

// Routes live in the URL hash (#/predict, #/notes/mrt) so links, reloads and the back button work
// without server-side routing.
// #/result/<id> and #/outlook/<id> name a prediction, so a reload or a copied link opens the same one.
function parseHash() {
  const [page = '', id, extra] = window.location.hash.replace(/^#\/?/, '').split('/')
  return { page: page || 'home', id, extra }
}

function useRoute() {
  const [route, setRoute] = useState(parseHash)
  useEffect(() => {
    const on = () => { setRoute(parseHash()); window.scrollTo({ top: 0 }) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  // `replace` swaps the current history entry: for redirects, so the Back button never lands on one again.
  // The page scrolls to the top only when it changes.
  const go = (to, { replace = false } = {}) => {
    const before = parseHash().page
    window.history[replace ? 'replaceState' : 'pushState'](null, '', `#/${to === 'home' ? '' : to}`)
    const next = parseHash()
    setRoute(next)
    if (next.page !== before) window.scrollTo({ top: 0 })
  }
  return [route, go]
}

const TITLES = {
  features: 'Features', pricing: 'Plans and pricing', notes: 'Notes on the method', terms: 'Terms and privacy',
  login: 'Log in', signup: 'Create an account', forgot: 'Reset your password', predict: 'Predict a flat',
  result: 'Your prediction', outlook: 'Future outlook', saved: 'Saved predictions', properties: 'My properties', compare: 'Compare',
  premium: 'Premium', account: 'Account', admin: 'Admin',
}

// Who can open each page. Anything not listed is public.
const MEMBER_PAGES = ['predict', 'result', 'outlook', 'properties', 'saved', 'compare', 'premium', 'account', 'admin']
const GUEST_ONLY = ['login', 'signup', 'forgot']
const PUBLIC_PAGES = ['home', 'features', 'pricing', 'terms', 'notes']

// Visitors see the product; signed-in users see the tools.
const GUEST_LINKS = [
  ['features', 'Features', 'var(--sun)'],
  ['pricing', 'Pricing', 'var(--coral)'],
  ['notes/testing', 'How it works', 'var(--blue)'],
  ['notes', 'Notes', 'var(--mint)'],
]
const MEMBER_LINKS = [
  ['home', 'Dashboard', 'var(--ink)'],
  ['predict', 'Predict', 'var(--sun)'],
  ['result', 'Your prediction', 'var(--blue)'],
  ['outlook', 'Future outlook', 'var(--coral)'],
  ['properties', 'My properties', 'var(--mint)'],
  ['saved', 'Saved', 'var(--blush)'],
  ['compare', 'Compare', 'var(--lilac)'],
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
        <a className="pill sm line" href="#/login">Log in</a>
        <a className="pill sm dark" href="#/signup">Sign up free</a>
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
          <a role="menuitem" href="#/">Dashboard</a>
          <a role="menuitem" href="#/account">Account and profile</a>
          <a role="menuitem" href="#/properties">My properties</a>
          <a role="menuitem" href="#/saved">Saved predictions</a>
          <a role="menuitem" href="#/premium">{user.plan === 'premium' ? 'Subscription' : 'Get Premium'}</a>
          {user.role === 'admin' && <a role="menuitem" href="#/admin">Admin</a>}
          <button role="menuitem" onClick={onLogout}>Log out</button>
        </div>
      )}
    </div>
  )
}

function Nav({ page, id, resultId, user, onLogout }) {
  const base = user ? MEMBER_LINKS : GUEST_LINKS
  const links = user?.role === 'admin' ? [...base, ['admin', 'Admin', 'var(--ink)']] : base
  const current = (l) => (l === 'notes/testing' ? page === 'notes' && id === 'testing' : l === 'notes' ? page === 'notes' && id !== 'testing' : page === l)
  return (
    <nav className="nav" aria-label="Main">
      <Logo />
      <div className="links">
        {links.map(([lid, label, color]) => {
          const off = lid === 'result' && !resultId
          const to = lid === 'home' ? '' : resultId && ['result', 'outlook'].includes(lid) ? `${lid}/${resultId}` : lid
          return (
            <a key={lid} className="nl" href={off ? undefined : `#/${to}`} aria-current={current(lid) ? 'page' : undefined}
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

// Rebuild the form's extra-detail answers from a stored request, so "Change the details" keeps them.
const answersFrom = (details = []) => Object.fromEntries(details.map((d) => [d.category_id, { option_ids: d.option_ids, quantity: d.quantity, year_done: d.year_done }]))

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
  const [after, setAfter] = useState(null) // the page to open once the user has logged in
  const [opening, setOpening] = useState(false) // fetching the prediction named in the address
  const shown = useRef(null) // id of the prediction on screen
  const ended = useRef(false) // the server ended the session (expired, or signed out on another device)
  const seq = useRef(0)
  const plan = user?.premium ? 'premium' : 'free'
  const lastPlan = useRef(plan)

  const loadMeta = () => { setMetaErr(null); getMeta().then(setMeta).catch((e) => setMetaErr(e.message)) }
  useEffect(loadMeta, [])
  useEffect(() => { getMe().then((r) => setUser(r.user)).catch(() => setUser(null)) }, [])
  useEffect(() => {
    const on = () => { ended.current = true; setUser((u) => (u ? null : u)) }
    window.addEventListener('session-ended', on)
    return () => window.removeEventListener('session-ended', on)
  }, [])
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 6000)
    return () => clearTimeout(t)
  }, [notice])

  // Visitors cannot open the tools: send them to log in, then on to the page they wanted.
  // Signed-in users skip the log-in and sign-up pages.
  const wanted = route.page === 'dashboard' ? 'home' : route.page
  useEffect(() => {
    if (user === undefined) return
    if (!user && MEMBER_PAGES.includes(wanted)) {
      setAfter([wanted, route.id, route.extra].filter(Boolean).join('/'))
      setNotice(ended.current ? 'You have been logged out. Log in again to continue.' : 'Log in or create a free account to use this part of the site.')
      ended.current = false
      go('login', { replace: true })
    } else if (user && GUEST_ONLY.includes(wanted)) go('home', { replace: true })
    else if (!user && PUBLIC_PAGES.includes(wanted)) setAfter(null)
  }, [user, wanted]) // eslint-disable-line react-hooks/exhaustive-deps

  // Open the prediction named in the address when it is not the one on screen (a reload, a link, Back or Forward).
  const onPrediction = wanted === 'result' || wanted === 'outlook'
  useEffect(() => {
    if (!user || !onPrediction) return
    if (route.id && route.id !== shown.current) {
      let live = true
      setOpening(true)
      getPrediction(route.id).then((snap) => { if (live) showStored(snap) })
        .catch((e) => {
          if (!live) return
          setNotice(e.status === 404 ? 'That prediction was not found. It may belong to another account.' : e.message)
          go(wanted === 'outlook' ? 'outlook' : 'predict', { replace: true })
        })
        .finally(() => { if (live) setOpening(false) })
      return () => { live = false; setOpening(false) }
    }
    if (!route.id) {
      if (shown.current) go(`${wanted}/${shown.current}`, { replace: true })
      else if (wanted === 'result') go('predict', { replace: true })
    }
  }, [user?.user_id, wanted, route.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const address = onPrediction && result ? `${titleCase(result.inputs_used.address)}, ` : ''
  useEffect(() => {
    const t = wanted === 'home' ? (user ? 'Dashboard' : null) : TITLES[wanted]
    document.title = t ? `${address}${t} | Property Insights` : 'Property Insights: what your HDB flat is worth, today and in ten years'
  }, [wanted, user, address])

  // One request path for a new flat, a new scenario or a plan change. Replies to older requests are dropped.
  const run = async (p, sc, nextPage) => {
    const id = ++seq.current
    setBusy(true); setError(null)
    try {
      const r = await createPrediction({ ...p, scenario: sc })
      if (id !== seq.current) return
      setResult(r)
      shown.current = r.prediction_id
      // keep the chosen year if this result has it, otherwise show the furthest year it does have
      if (!r.future[0].horizons.some((h) => h.years === horizon && h.available)) setHorizon(Math.max(...r.future[0].horizons.filter((h) => h.available).map((h) => h.years)))
      // a new prediction opens its page; a new scenario or plan updates the page it was asked from
      const here = parseHash().page
      if (nextPage) go(`${nextPage}/${r.prediction_id}`)
      else if (here === 'result' || here === 'outlook') go(`${here}/${r.prediction_id}`, { replace: true })
    } catch (e) {
      if (id !== seq.current || e.code === 'login_required') return
      if (nextPage) setError({ message: e.message, field: e.field, code: e.code })
      else { // nothing changed on screen, so put the scenario back and say why
        setNotice(e.message)
        setScenario(result?.future.at(-1).scenario || 'baseline')
      }
    } finally {
      if (id === seq.current) setBusy(false)
    }
  }

  // When the plan changes (subscribe, cancel, admin change), predict the current flat again for that plan.
  useEffect(() => {
    if (user === undefined || lastPlan.current === plan) return
    lastPlan.current = plan
    const sc = plan === 'premium' ? scenario : 'baseline'
    if (plan !== 'premium') { setScenario('baseline'); if (horizon > 3) setHorizon(3) }
    if (!user) return
    if (payload && !result?.saved_at) run(payload, sc)
    // a saved prediction keeps its figures; reloading it adds the Premium parts if it was made on the Free plan
    else if (result?.saved_at && plan === 'premium') getPrediction(result.prediction_id).then(setResult).catch(() => {})
  }, [plan, user]) // eslint-disable-line react-hooks/exhaustive-deps

  const submit = ({ payload: p, form: f }) => { setForm(f); setPrefill(null); setPayload(p); setScenario('baseline'); run(p, 'baseline', 'result') }
  const pickScenario = (sc) => { setScenario(sc); if (payload) run(payload, sc) }
  // Premium opened from a locked feature returns there once the plan is active
  const upgrade = () => { setAfter([route.page, route.id, route.extra].filter(Boolean).join('/')); go('premium') }

  const onSave = async () => {
    if (!result) return
    try {
      const r = await savePrediction(result.prediction_id)
      setResult((cur) => (cur && cur.prediction_id === result.prediction_id ? { ...cur, saved_at: r.saved_at } : cur))
      setNotice(r.already_saved ? 'This prediction is already saved.' : 'Prediction saved. Find it under Saved or on your dashboard.')
    } catch (e) {
      setNotice(e.message)
    }
  }
  const onKeep = async (purpose) => {
    try {
      const p = await addProperty({ prediction_id: result.prediction_id, purpose })
      setResult((cur) => (cur && cur.prediction_id === result.prediction_id ? { ...cur, property_id: p.property_id } : cur))
      setNotice('Added to My properties.')
      go(`properties/${p.property_id}`)
    } catch (e) {
      setNotice(e.message)
    }
  }
  const onReport = async () => {
    if (!user?.premium) { upgrade(); return }
    try { await downloadReport(result.prediction_id) } catch (e) { setNotice(e.message) }
  }

  const clearWork = () => { seq.current++; setResult(null); setPayload(null); setForm(null); setPrefill(null); setError(null); setBusy(false); setScenario('baseline'); setHorizon(3); shown.current = null }
  const onAuthed = (u, isNew = false) => {
    lastPlan.current = u.premium ? 'premium' : 'free'
    clearWork()
    setUser(u)
    // a new account always starts on its dashboard; logging in returns to the page that asked for it
    const next = isNew ? 'home' : after || 'home'
    setAfter(null)
    setNotice(isNew ? 'Your account is ready. This is your dashboard.' : null)
    go(next)
  }
  const onLogout = async () => {
    await logout().catch(() => {})
    go('home')
    clearWork(); setUser(null); setNotice('You are logged out.')
  }
  const onDeleted = () => { go('home'); clearWork(); setUser(null); setNotice('Your account and everything saved with it have been deleted.') }

  // Put a stored prediction on screen, with the form filled in the same way.
  const showStored = (snap) => {
    const { scenario: sc = 'baseline', ...p } = snap.request
    seq.current++ // ignore any prediction still in flight
    shown.current = snap.prediction_id
    const { flat_type, floor_area_sqm, storey_range, flat_model } = snap.inputs_used
    const years = snap.future[0].horizons.filter((h) => h.available).map((h) => h.years)
    if (!years.includes(horizon)) setHorizon(Math.max(...years))
    setResult(snap); setPayload(p); setScenario(sc); setError(null); setBusy(false)
    setForm({ answers: answersFrom(p.details), values: { flat_type, floor_area_sqm, storey_range, flat_model } }); setPrefill(p.address)
  }
  const openSaved = (id) => go(`result/${id}`)
  const compareSelected = (ids) => go(`compare/saved/${ids.join(',')}`)
  const dashboardAction = (a) => go(a.open_details ? 'predict/details' : a.route)

  if (metaErr) return <main className="h-wrap" style={{ paddingTop: 40 }}><p className="err" role="alert">{metaErr}</p><button className="pill dark" onClick={loadMeta}>Try again</button></main>
  if (!meta || user === undefined) return <main className="h-wrap" style={{ paddingTop: 40 }}><span className="loading" /> Loading</main>

  // A page that is about to redirect renders nothing, so its content never flashes.
  const blocked = (!user && MEMBER_PAGES.includes(wanted)) || (user && GUEST_ONLY.includes(wanted)) || (wanted === 'admin' && user?.role !== 'admin')
  const waiting = onPrediction && !!route.id && (opening || !result || shown.current !== route.id) && !busy
  const page = wanted
  const details = page === 'predict' && route.id === 'details'
  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main').focus() }}>Skip to the page</a>
      <Nav page={page} id={route.id} resultId={result?.prediction_id} user={user} onLogout={onLogout} />
      {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice(null)} aria-label="Dismiss">×</button></div>}
      <main id="main" tabIndex={-1}>
        {wanted === 'admin' && user && user.role !== 'admin' && (
          <div className="fo"><div className="gate"><p className="serif" style={{ margin: 0 }}>Only administrators can open this page.</p><a className="pill dark" href="#/">Back to your dashboard</a></div></div>
        )}
        {!blocked && waiting && <div className="fo"><p><span className="loading" /> Opening the prediction</p></div>}
        {!blocked && !waiting && (
          <>
            {page === 'home' && (user ? <Dashboard user={user} onAction={dashboardAction} onOpenSaved={openSaved} /> : <Home meta={meta} />)}
            {page === 'features' && <FeaturesPage meta={meta} user={user} />}
            {page === 'pricing' && <FeaturesPage meta={meta} user={user} focus="pricing" />}
            {page === 'login' && <LoginPage pending={after} onAuthed={onAuthed} />}
            {page === 'signup' && <SignupPage meta={meta} onAuthed={onAuthed} />}
            {page === 'forgot' && <ForgotPage meta={meta} onDone={() => { setNotice('Your password has been reset. Log in with the new one.'); go('login') }} />}
            {page === 'terms' && <TermsPage />}
            {page === 'predict' && (
              <PredictForm key={`${prefill ? `prefill-${prefill}` : form ? 'edit' : 'new'}${details ? '-details' : ''}`} meta={meta} initial={form} prefill={prefill}
                busy={busy} error={error} onSubmit={submit} openDetails={details || user.profile?.intent === 'selling'} plan={plan} />
            )}
            {page === 'result' && result && (
              <ResultView result={result} plan={plan} horizon={horizon} setHorizon={setHorizon}
                onEdit={() => go('predict')} onNew={() => { setForm(null); setPrefill(null); setError(null); go('predict') }} onAddDetails={() => go('predict/details')} onRepredict={() => payload && run(payload, scenario)} onOutlook={() => go(`outlook/${result.prediction_id}`)} onUpgrade={upgrade} onSave={onSave} onReport={onReport} onKeep={onKeep} />
            )}
            {page === 'outlook' && (
              <OutlookPage result={result} plan={plan} horizon={horizon} setHorizon={setHorizon} scenario={scenario}
                setScenario={pickScenario} busy={busy} onStart={() => go('predict')} onUpgrade={upgrade} />
            )}
            {page === 'account' && <AccountPage meta={meta} user={user} onChanged={setUser} onLogout={onLogout} onDeleted={onDeleted} />}
            {page === 'properties' && (route.id
              ? <PropertyPage key={route.id} id={route.id} edit={route.extra === 'edit'} meta={meta} plan={plan} onOpen={openSaved} onUpgrade={upgrade} onLeave={(to) => go(to, { replace: true })} />
              : <PropertiesPage user={user} onCompare={compareSelected} onUpgrade={upgrade} />)}
            {page === 'saved' && <SavedPage user={user} onOpen={openSaved} onCompare={compareSelected} onUpgrade={upgrade} />}
            {page === 'compare' && <ComparePage user={user} meta={meta} tab={route.id === 'saved' ? 'saved' : 'towns'} ids={route.extra ? route.extra.split(',').slice(0, 3) : []} onUpgrade={upgrade} />}
            {page === 'premium' && (
              <PremiumPage user={user} meta={meta} onChanged={(u) => {
                const started = !user.premium && u.premium
                setUser(u)
                if (started) {
                  setNotice('Premium is on. Every feature is open to you now.')
                  if (after) { setAfter(null); go(after, { replace: true }) }
                }
              }} />
            )}
            {page === 'admin' && <AdminPage meta={meta} user={user} tab={route.id || 'overview'} id={route.extra} onChanged={setUser} onLeave={go} />}
            {page === 'notes' && <Notes id={route.id} />}
            {![...PUBLIC_PAGES, ...GUEST_ONLY, ...MEMBER_PAGES].includes(page) && (
              <div className="fo"><div className="gate"><p className="serif" style={{ margin: 0 }}>There is no page here.</p><a className="pill dark" href="#/">{user ? 'Go to your dashboard' : 'Go to the home page'}</a></div></div>
            )}
          </>
        )}
      </main>
      <Footer today={meta.today.label} user={user} />
    </>
  )
}
