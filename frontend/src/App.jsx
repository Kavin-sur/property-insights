import { useEffect, useRef, useState } from 'react'
import PredictForm from './components/PredictForm'
import ResultView from './components/ResultView'
import OutlookPage from './components/OutlookPage'
import { Logo } from './components/ui'
import { getMeta, createPrediction } from './api'

const load = (k, d) => { try { return localStorage.getItem(k) || d } catch { return d } }
const save = (k, v) => { try { localStorage.setItem(k, v) } catch { /* storage unavailable */ } }

function Nav({ page, setPage, hasResult, plan, setPlan }) {
  const link = (id, label, color, disabled) => (
    <button className="nl" aria-current={page === id ? 'page' : undefined} disabled={disabled} onClick={() => setPage(id)}>
      <i style={{ background: color }} />{label}
    </button>
  )
  return (
    <nav className="nav" aria-label="Main">
      <Logo onClick={() => setPage('predict')} aria-label="Property Insights, home" />
      <div className="links">
        {link('predict', 'Predict', 'var(--sun)')}
        {link('result', 'Your prediction', 'var(--iris)', !hasResult)}
        {link('outlook', 'Future outlook', 'var(--coral)')}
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
  const [page, setPage] = useState('predict')
  const [plan, setPlanState] = useState(() => (load('pi-plan', 'free') === 'premium' ? 'premium' : 'free'))
  const [form, setForm] = useState(null)
  const [payload, setPayload] = useState(null)
  const [result, setResult] = useState(null)
  const [scenario, setScenario] = useState('baseline')
  const [horizon, setHorizon] = useState(5)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const seq = useRef(0)

  useEffect(() => { getMeta().then(setMeta).catch((e) => setMetaErr(e.message)) }, [])
  useEffect(() => { window.scrollTo({ top: 0 }) }, [page])

  // One request path for everything: a new flat, a new scenario or a plan change. Stale replies are dropped.
  const run = async (p, sc, pl, nextPage) => {
    const id = ++seq.current
    setBusy(true); setError(null)
    try {
      const r = await createPrediction({ ...p, scenario: sc }, pl)
      if (id !== seq.current) return
      setResult(r)
      if (!r.future[0].horizons.some((h) => h.years === horizon && h.available)) setHorizon(5)
      if (nextPage) setPage(nextPage)
    } catch (e) {
      if (id !== seq.current) return
      setError({ message: e.message, field: e.field, code: e.code })
      if (nextPage) setPage('predict')
    } finally {
      if (id === seq.current) setBusy(false)
    }
  }

  const submit = ({ payload: p, form: f }) => { setForm(f); setPayload(p); setScenario('baseline'); run(p, 'baseline', plan, 'result') }
  const setPlan = (pl) => {
    setPlanState(pl); save('pi-plan', pl)
    const sc = pl === 'premium' ? scenario : 'baseline'
    if (pl !== 'premium') { setScenario('baseline'); if (horizon === 10) setHorizon(5) }
    if (payload) run(payload, sc, pl)
  }
  const pickScenario = (sc) => { setScenario(sc); if (payload) run(payload, sc, plan) }
  const upgrade = () => setPlan('premium')

  if (metaErr) return <main className="fo"><p className="err" role="alert">{metaErr}</p></main>
  if (!meta) return <main className="fo"><span className="loading" /> Loading</main>

  return (
    <>
      <Nav page={page} setPage={setPage} hasResult={!!result} plan={plan} setPlan={setPlan} />
      <main>
        {page === 'predict' && <PredictForm key={form ? 'edit' : 'new'} meta={meta} initial={form} busy={busy} error={error} onSubmit={submit} />}
        {page === 'result' && result && (
          <ResultView result={result} plan={plan} horizon={horizon} setHorizon={setHorizon}
            onEdit={() => setPage('predict')} onOutlook={() => setPage('outlook')} onUpgrade={upgrade} />
        )}
        {page === 'outlook' && (
          <OutlookPage result={result} plan={plan} horizon={horizon} setHorizon={setHorizon} scenario={scenario}
            setScenario={pickScenario} busy={busy} onStart={() => setPage('predict')} onUpgrade={upgrade} />
        )}
      </main>
      <footer className="fo fine" style={{ paddingTop: 0 }}>
        Prototype for coursework. Predictions are indicative, not valuations. Today’s level: {meta.today.label} (HDB Resale Price Index {meta.today.hdb_rpi}).
      </footer>
    </>
  )
}
