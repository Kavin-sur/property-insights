import { useEffect, useRef, useState } from 'react'
import Home from './components/Home'
import Notes from './components/Notes'
import Footer from './components/Footer'
import PredictForm from './components/PredictForm'
import ResultView from './components/ResultView'
import OutlookPage from './components/OutlookPage'
import { Logo } from './components/ui'
import { getMeta, createPrediction } from './api'

const load = (k, d) => { try { return localStorage.getItem(k) || d } catch { return d } }
const save = (k, v) => { try { localStorage.setItem(k, v) } catch { /* storage unavailable */ } }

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
  ['home', 'Home', 'var(--ink)'],
  ['predict', 'Predict', 'var(--sun)'],
  ['result', 'Your prediction', 'var(--blue)'],
  ['outlook', 'Future outlook', 'var(--coral)'],
  ['notes', 'Notes', 'var(--mint)'],
]

function Nav({ page, hasResult, plan, setPlan }) {
  return (
    <nav className="nav" aria-label="Main">
      <Logo />
      <div className="links">
        {LINKS.map(([id, label, color]) => {
          const off = id === 'result' && !hasResult
          return (
            <a key={id} className="nl" href={off ? undefined : `#/${id === 'home' ? '' : id}`} aria-current={page === id ? 'page' : undefined}
              aria-disabled={off || undefined} title={off ? 'Predict a flat first' : undefined}>
              <i style={{ background: color }} />{label}
            </a>
          )
        })}
      </div>
      <div className="plan">
        <span>Demo plan</span>
        <div className="seg" role="group" aria-label="Demo plan">
          <button aria-pressed={plan === 'free'} onClick={() => setPlan('free')}>Free</button>
          <button aria-pressed={plan === 'premium'} onClick={() => setPlan('premium')}>Premium</button>
        </div>
      </div>
    </nav>
  )
}

export default function App() {
  const [meta, setMeta] = useState(null)
  const [metaErr, setMetaErr] = useState(null)
  const [route, go] = useRoute()
  const [plan, setPlanState] = useState(() => (load('pi-plan', 'free') === 'premium' ? 'premium' : 'free'))
  const [form, setForm] = useState(null)
  const [prefill, setPrefill] = useState(null)
  const [payload, setPayload] = useState(null)
  const [result, setResult] = useState(null)
  const [scenario, setScenario] = useState('baseline')
  const [horizon, setHorizon] = useState(5)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const seq = useRef(0)

  useEffect(() => { getMeta().then(setMeta).catch((e) => setMetaErr(e.message)) }, [])

  // One request path for a new flat, a new scenario or a plan change. Replies to older requests are dropped.
  const run = async (p, sc, pl, nextPage) => {
    const id = ++seq.current
    setBusy(true); setError(null)
    try {
      const r = await createPrediction({ ...p, scenario: sc }, pl)
      if (id !== seq.current) return
      setResult(r)
      if (!r.future[0].horizons.some((h) => h.years === horizon && h.available)) setHorizon(5)
      if (nextPage) go(nextPage)
    } catch (e) {
      if (id !== seq.current) return
      setError({ message: e.message, field: e.field, code: e.code })
      if (nextPage) go('predict')
    } finally {
      if (id === seq.current) setBusy(false)
    }
  }

  const submit = ({ payload: p, form: f }) => { setForm(f); setPrefill(null); setPayload(p); setScenario('baseline'); run(p, 'baseline', plan, 'result') }
  const setPlan = (pl) => {
    setPlanState(pl); save('pi-plan', pl)
    const sc = pl === 'premium' ? scenario : 'baseline'
    if (pl !== 'premium') { setScenario('baseline'); if (horizon === 10) setHorizon(5) }
    if (payload) run(payload, sc, pl)
  }
  const pickScenario = (sc) => { setScenario(sc); if (payload) run(payload, sc, plan) }
  const lookup = (address) => { setForm(null); setPrefill(address); go('predict') }

  if (metaErr) return <main className="h-wrap" style={{ paddingTop: 40 }}><p className="err" role="alert">{metaErr}</p></main>
  if (!meta) return <main className="h-wrap" style={{ paddingTop: 40 }}><span className="loading" /> Loading</main>

  const page = route.page === 'result' && !result ? 'predict' : route.page
  return (
    <>
      <Nav page={page} hasResult={!!result} plan={plan} setPlan={setPlan} />
      <main>
        {page === 'home' && <Home meta={meta} onLookup={lookup} />}
        {page === 'predict' && (
          <PredictForm key={prefill ? `prefill-${prefill}` : form ? 'edit' : 'new'} meta={meta} initial={form} prefill={prefill}
            busy={busy} error={error} onSubmit={submit} />
        )}
        {page === 'result' && (
          <ResultView result={result} plan={plan} horizon={horizon} setHorizon={setHorizon}
            onEdit={() => go('predict')} onOutlook={() => go('outlook')} onUpgrade={() => setPlan('premium')} />
        )}
        {page === 'outlook' && (
          <OutlookPage result={result} plan={plan} horizon={horizon} setHorizon={setHorizon} scenario={scenario}
            setScenario={pickScenario} busy={busy} onStart={() => go('predict')} onUpgrade={() => setPlan('premium')} />
        )}
        {page === 'notes' && <Notes id={route.id} />}
      </main>
      <Footer today={meta.today.label} />
    </>
  )
}
