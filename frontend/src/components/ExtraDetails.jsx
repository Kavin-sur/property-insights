import { useEffect, useState } from 'react'
import { site, getCategories } from '../api'
import { detailsPayload } from '../detailAnswers'

const pctLabel = (p) => `${p > 0 ? '+' : p < 0 ? '−' : '±'}${Math.abs(p)}%`

function Category({ c, a = {}, set, firstYear, thisYear }) {
  const ids = a.option_ids || []
  const pick = (id) => {
    if (c.input_type === 'multi') set({ ...a, option_ids: ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id] })
    else set({ ...a, option_ids: ids.includes(id) ? [] : [id] })
  }
  const answered = c.input_type === 'count' ? a.quantity > 0 : ids.length > 0
  const years = []
  for (let y = thisYear; y >= firstYear; y--) years.push(y)
  const lab = `xd-${c.category_id}`
  return (
    <div className={`xd-cat${answered ? ' on' : ''}`} role="group" aria-labelledby={lab}>
      <div className="xd-head">
        <b id={lab}>{c.name}</b>
        {c.description && <span className="small muted">{c.description}</span>}
      </div>
      {c.input_type === 'count' ? (
        <div className="xd-count">
          <button type="button" className="chip" aria-label={`Fewer ${c.unit_label}`} disabled={!a.quantity} onClick={() => set({ ...a, quantity: Math.max(0, (a.quantity || 0) - 1) })}>−</button>
          <output aria-live="polite">{a.quantity || 0} {c.unit_label}</output>
          <button type="button" className="chip" aria-label={`More ${c.unit_label}`} disabled={(a.quantity || 0) >= c.max_count} onClick={() => set({ ...a, quantity: (a.quantity || 0) + 1 })}>+</button>
          <span className="small muted">{pctLabel(c.options[0].effect_pct)} each, up to {c.max_count}</span>
        </div>
      ) : (
        <div className="chips">
          {c.options.map((o) => (
            <button key={o.option_id} type="button" className="chip" aria-pressed={ids.includes(o.option_id)} onClick={() => pick(o.option_id)}>
              {o.label} <span className="xd-eff">{pctLabel(o.effect_pct)}</span>
            </button>
          ))}
        </div>
      )}
      {answered && c.life_years && (
        <div className="xd-year">
          <label htmlFor={`${lab}-y`} className="small">Year done</label>
          <select id={`${lab}-y`} className="inp mini" value={a.year_done || ''} onChange={(e) => set({ ...a, year_done: e.target.value ? Number(e.target.value) : null })} aria-invalid={!a.year_done || undefined}>
            <option value="">Choose a year</option>
            {years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <span className="small muted">Counts in full when new, and wears off over {c.life_years} years.</span>
        </div>
      )}
    </div>
  )
}

// Optional extra details. Collapsed unless the user opened it or is selling.
export default function ExtraDetails({ answers, setAnswers, open, setOpen, block, onCats }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { getCategories().then((d) => { setData(d); onCats(d.categories) }).catch((e) => setErr(e.message)) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const cats = data?.categories || []
  const count = detailsPayload(cats, answers).length
  const groups = [...new Set(cats.map((c) => c.group_name))]
  const firstYear = block?.lease_commence_year || 1966
  return (
    <section className={`xd${open ? ' open' : ''}`} aria-labelledby="xd-title">
      <button type="button" className="xd-toggle" aria-expanded={open} aria-controls="xd-body" onClick={() => setOpen(!open)}>
        <span id="xd-title"><b>Extra details</b> <span className="muted">(optional)</span></span>
        <span className="small">{count ? `${count} added` : 'Renovations, fittings, condition and position'}</span>
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" className="xd-chev"><path d="M3 5l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>
      </button>
      {open && (
        <div id="xd-body" className="xd-body">
          <p className="muted" style={{ marginTop: 0 }}>
            Sale records do not say whether a flat was renovated or how it faces, so the model cannot see these. Add what applies and skip the rest.
            Each answer moves the estimate by the amount shown, set by our team from what buyers typically pay for it. Together they can move it by at most {site.details.cap_pct}%,
            and the result shows them separately from the model’s own estimate.
          </p>
          {err && <p className="err" role="alert">{err}</p>}
          {!data && !err && <p><span className="loading" /> Loading</p>}
          {groups.map((g) => (
            <div key={g} className="xd-group">
              <h3 className="lab">{g}</h3>
              {cats.filter((c) => c.group_name === g).map((c) => (
                <Category key={c.category_id} c={c} a={answers[c.category_id]} firstYear={firstYear} thisYear={data.this_year}
                  set={(v) => setAnswers({ ...answers, [c.category_id]: v })} />
              ))}
            </div>
          ))}
          {count > 0 && <button type="button" className="pill sm line" onClick={() => setAnswers({})}>Clear all extra details</button>}
        </div>
      )}
    </section>
  )
}
