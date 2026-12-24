import { useEffect, useState } from 'react'
import { site, getProperty, updateProperty, predictProperty, removeProperty, getCategories, listOf, sgd, sgdK, titleCase, flatLabel, storeyLabel, dateLabel } from '../api'
import { seriesFor } from '../series'
import { Timeline, LockIcon } from './ui'
import OfferCheck from './OfferCheck'
import PredictForm from './PredictForm'
const PURPOSE = { own: 'I own it', considering: 'I’m considering it' }

const yearsLabel = (y) => `${y} ${y === 1 ? 'year' : 'years'}`
const signed = (n) => `${n >= 0 ? '+' : '−'}${sgd(Math.abs(n))}`
const answersFrom = (details = []) => Object.fromEntries(details.map((d) => [d.category_id, { option_ids: d.option_ids, quantity: d.quantity, year_done: d.year_done }]))

// The kept extra details in words. A detail that is no longer offered is left out.
function detailText(cats, details) {
  return (details || []).flatMap((d) => {
    const c = cats.find((x) => x.category_id === d.category_id)
    if (!c) return []
    const what = c.input_type === 'count' ? `${d.quantity} ${c.unit_label}` : c.options.filter((o) => d.option_ids.includes(o.option_id)).map((o) => o.label).join(', ')
    return [`${c.name}: ${what}${d.year_done ? ` (${d.year_done})` : ''}`]
  })
}

export default function PropertyPage({ id, edit, meta, plan, onOpen, onUpgrade, onLeave }) {
  const [page, setPage] = useState(null)
  const [cats, setCats] = useState([])
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(null) // 'predict', 'save' or 'remove' while its request runs
  const [formErr, setFormErr] = useState(null)
  const [name, setName] = useState(null) // the new name while renaming
  const [asking, setAsking] = useState(false) // confirming the removal
  useEffect(() => { getProperty(id).then(setPage).catch((e) => setErr(e.message)) }, [id, plan])
  useEffect(() => { getCategories().then((d) => setCats(d.categories)).catch(() => {}) }, [])

  const back = <p style={{ margin: '0 0 6px' }}><a href="#/properties">My properties</a></p>
  if (!page) return <div className="fo">{back}{err ? <p className="err" role="alert">{err}</p> : <p><span className="loading" /> Loading</p>}</div>

  const act = async (what, fn, done) => {
    setBusy(what); setErr(null); setMsg(null)
    try { const next = await fn(); if (next) setPage(next); if (done) setMsg(done(next)); return true } catch (e) { setErr(e.message); return false } finally { setBusy(null) }
  }
  const outcome = (next) => {
    const h = next.history[0]
    return h.change ? `New result added: ${sgd(h.estimated_price)} today, ${signed(h.change)} from the last one.` : `New result added: ${sgd(h.estimated_price)} today, the same as the last one.`
  }

  if (edit) {
    const { address, details, ...values } = page.inputs
    const submit = async ({ payload }) => {
      setBusy('predict'); setFormErr(null)
      try {
        const next = await predictProperty(id, { ...payload, address })
        setPage(next); setMsg(outcome(next)); setErr(null); onLeave(`properties/${id}`)
      } catch (e) { setFormErr({ message: e.message, field: e.field }) } finally { setBusy(null) }
    }
    return (
      <PredictForm meta={meta} plan={plan} prefill={address} initial={{ values, answers: answersFrom(details) }} busy={busy === 'predict'} error={formErr} onSubmit={submit} openDetails
        kept={{ name: page.name, onCancel: () => onLeave(`properties/${id}`) }} />
    )
  }

  const r = page.latest
  const base = r?.future[0]
  const extras = detailText(cats, page.inputs.details)
  const rename = async (e) => {
    e.preventDefault()
    if (await act('save', () => updateProperty(id, { name: name.trim() }))) setName(null)
  }
  const cells = r ? site.horizons.map((y) => base.horizons.find((x) => x.years === y) || { years: y, available: false }) : []
  const locked = cells.some((c) => !c.available && site.premium_horizons.includes(c.years)) && plan !== 'premium'

  return (
    <div className="fo prop">
      {back}
      <div className="fo-head" style={{ marginTop: 0 }}>
        <div>
          {name === null ? <h1 className="serif d2">{page.name}</h1> : (
            <form className="sv-label" onSubmit={rename}>
              <input className="mini" value={name} maxLength={80} autoFocus aria-label="Name" onChange={(e) => setName(e.target.value)} />
              <button className="pill sm dark" disabled={!name.trim() || busy === 'save'}>Save name</button>
              <button type="button" className="pill sm line" onClick={() => setName(null)}>Cancel</button>
            </form>
          )}
          <p className="muted" style={{ margin: '8px 0 0' }}>{titleCase(page.inputs.address)}, {flatLabel(page.inputs.flat_type)}, {page.inputs.floor_area_sqm} sqm, storey {storeyLabel(page.inputs.storey_range)}</p>
        </div>
        <div className="seg" role="group" aria-label="Why you keep this flat">
          {Object.entries(PURPOSE).map(([k, label]) => <button key={k} type="button" aria-pressed={page.purpose === k} disabled={!!busy} onClick={() => page.purpose !== k && act('save', () => updateProperty(id, { purpose: k }))}>{label}</button>)}
        </div>
      </div>
      <div className="acts" style={{ margin: '6px 0 0' }}>
        <button className="pill dark" disabled={!!busy} onClick={() => act('predict', () => predictProperty(id), outcome)}>{busy === 'predict' && <span className="loading" />}Predict again</button>
        <a className="pill line" href={`#/properties/${id}/edit`}>Edit details</a>
        {r && <button className="pill line" onClick={() => onOpen(r.prediction_id)}>See the full result</button>}
        <button className="pill line" onClick={() => setName(page.name)}>Rename</button>
        <button className="pill line" onClick={() => setAsking(true)}>Remove</button>
      </div>
      {asking && (
        <div className="confirm-box" role="alertdialog" aria-label="Remove this property" style={{ marginTop: 18 }}>
          <p style={{ marginTop: 0 }}>Remove {page.name} from My properties? Predictions you saved stay under Saved.</p>
          <div className="acts" style={{ marginTop: 0 }}>
            <button className="pill line" autoFocus onClick={() => setAsking(false)}>Keep it</button>
            <button className="pill danger" disabled={!!busy} onClick={async () => { if (await act('remove', () => removeProperty(id))) onLeave('properties') }}>Remove</button>
          </div>
        </div>
      )}
      {err && <p className="err" role="alert">{err}</p>}
      {msg && <p className="okmsg" role="status">{msg}</p>}

      {r && (
        <section className="prop-now">
          <div>
            <h2 className="sec">Today and in the future</h2>
            <p className="muted" style={{ marginTop: 0 }}>From the result of {dateLabel(r.created_at)}, with the same flat details and the baseline outlook for every year.</p>
            <div className="tbl-scroll"><table className="tbl prop-years">
              <thead><tr><th>When</th><th className="r">Price</th><th className="r">Change</th><th className="r">Likely range</th></tr></thead>
              <tbody>
                <tr className="you"><td>Today</td><td className="r">{sgd(r.estimated_price)}</td><td className="r" /><td className="r">{sgdK(r.lower_bound)}–{sgdK(r.upper_bound)}</td></tr>
                {cells.map((c) => (c.available
                  ? <tr key={c.years}><td>In {yearsLabel(c.years)}</td><td className="r"><b>{sgd(c.predicted_price)}</b></td><td className="r">{signed(c.predicted_price - r.estimated_price)}</td><td className="r">{sgdK(c.lower_bound)}–{sgdK(c.upper_bound)}</td></tr>
                  : <tr key={c.years}><td>In {yearsLabel(c.years)}</td><td className="r" colSpan="3">{locked && site.premium_horizons.includes(c.years) ? <button className="lock" style={{ border: 0, cursor: 'pointer' }} onClick={onUpgrade}><LockIcon /> Premium</button> : <span className="muted">Predict again to see this year</span>}</td></tr>))}
              </tbody>
            </table></div>
          </div>
          <Timeline today={r.estimated_price} series={seriesFor([base])} lockedFrom={locked ? site.premium_horizons[0] : null} onUnlock={onUpgrade} />
        </section>
      )}

      {r && page.purpose === 'considering' && <OfferCheck page={page} onChanged={setPage} />}

      <section className="acc-sec">
        <h2 className="sec"><i className="dot" style={{ background: 'var(--mint)' }} />Extra details</h2>
        {extras.length ? <ul className="prop-extras">{extras.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="muted" style={{ marginTop: 0 }}>None added.</p>}
        <p className="muted">{page.purpose === 'own' ? 'Renovated or changed something?' : 'Renovated, or a great view?'} <a href={`#/properties/${id}/edit`}>Edit the details</a> to get a new estimate.</p>
      </section>

      <section className="acc-sec">
        <h2 className="sec"><i className="dot" style={{ background: 'var(--blue)' }} />Results so far</h2>
        <div className="tbl-scroll"><table className="tbl nowrap">
          <thead><tr><th>Date</th><th className="r">Today’s price then</th><th className="r">Change</th><th>What changed</th><th /></tr></thead>
          <tbody>{page.history.map((h, i) => (
            <tr key={h.prediction_id}>
              <td>{dateLabel(h.created_at)}</td><td className="r">{sgd(h.estimated_price)}</td><td className="r">{h.change ? signed(h.change) : i === page.history.length - 1 ? '' : 'None'}</td>
              <td>{i === page.history.length - 1 ? 'First result' : h.changed.join(', ') || 'Nothing'}</td>
              <td className="r"><button className="linkbtn" onClick={() => onOpen(h.prediction_id)}>Open</button></td>
            </tr>
          ))}</tbody>
        </table></div>
        {plan !== 'premium' && <p className="fine">Premium adds the {listOf(site.premium_horizons)}-year predictions and lets you compare your flats side by side.</p>}
      </section>
    </div>
  )
}
