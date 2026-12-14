import { useEffect, useState } from 'react'
import { getTowns, compareTowns, listSaved, compareSaved, sgd, sgdK, titleCase, flatLabel, storeyLabel, dateLabel } from '../api'

const COLORS = ['var(--blue)', 'var(--alt)', 'var(--ink)']
const DEFAULT_TOWNS = ['TAMPINES', 'PUNGGOL']

// Quarterly median resale price for each town, one line per town, labelled at the line end.
function HistoryChart({ rows }) {
  const W = 1240, H = 300, L = 64, R = 130, T = 12, B = 28
  const all = rows.flatMap((r) => r.history.map((h) => h[1]))
  if (!all.length) return null
  const qx = (q) => +q.slice(0, 4) + (+q.slice(-1) - 1) / 4
  const xs = rows.flatMap((r) => r.history.map((h) => qx(h[0])))
  const x0 = Math.min(...xs), x1 = Math.max(...xs)
  const step = [50000, 100000, 200000].find((s) => (Math.max(...all) - Math.min(...all)) / s <= 6) || 250000
  const lo = Math.floor(Math.min(...all) / step) * step, hi = Math.ceil(Math.max(...all) / step) * step
  const X = (q) => L + ((qx(q) - x0) / (x1 - x0 || 1)) * (W - L - R)
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B)
  const ticks = []
  for (let v = lo; v <= hi; v += step) ticks.push(v)
  const years = []
  for (let y = Math.ceil(x0); y <= x1; y++) years.push(y)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="chart" role="img"
      aria-label={`Median resale price by quarter. ${rows.map((r) => `${titleCase(r.town)}: latest ${sgd(r.history.at(-1)?.[1] || 0)}`).join('. ')}`}>
      {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 10} y={Y(v) + 4} className="ax" textAnchor="end">{sgdK(v)}</text></g>)}
      {years.map((y) => <text key={y} x={L + ((y - x0) / (x1 - x0 || 1)) * (W - L - R)} y={H - 6} className="ax" textAnchor="middle">{y}</text>)}
      {rows.map((r, i) => (
        <g key={r.town}>
          <polyline points={r.history.map((h) => `${X(h[0])},${Y(h[1])}`).join(' ')} fill="none" stroke={COLORS[i]} strokeWidth="2.2" />
          {r.history.length > 0 && <text x={X(r.history.at(-1)[0]) + 10} y={Y(r.history.at(-1)[1]) + 5} className="dl" style={{ fill: COLORS[i] }}>{titleCase(r.town)}</text>}
        </g>
      ))}
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
    </svg>
  )
}

function TownsTab() {
  const [opts, setOpts] = useState(null)
  const [picked, setPicked] = useState(DEFAULT_TOWNS)
  const [flatType, setFlatType] = useState('4 ROOM')
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => { getTowns().then(setOpts).catch((e) => setErr(e.message)) }, [])
  useEffect(() => {
    const chosen = picked.filter(Boolean)
    if (new Set(chosen).size < 2) return
    let live = true
    setErr(null)
    compareTowns(chosen, flatType).then((r) => { if (live) setRows(r) }).catch((e) => { if (live) setErr(e.message) })
    return () => { live = false }
  }, [picked, flatType])

  const setTown = (i, v) => setPicked((p) => { const n = [...p]; n[i] = v; return n.filter((x, k) => x || k < 2) })
  const dup = new Set(picked.filter(Boolean)).size < picked.filter(Boolean).length
  const fmt = (v, f) => (v === null || v === undefined ? '—' : f(v))
  const lines = rows && [
    ['Median resale price', (r) => fmt(r.median_price, sgd), (r) => r.period],
    ['At today’s market level', (r) => fmt(r.median_price_today, sgd), (r) => `${r.today_label}, adjusted with the HDB price index`],
    ['Median price per sqm', (r) => fmt(r.median_psm, (v) => `${sgd(v)}`)],
    ['Sales in the last 12 months', (r) => r.sales.toLocaleString()],
    ['Typical floor area', (r) => fmt(r.median_area_sqm, (v) => `${v} sqm`)],
    ['Typical lease left', (r) => fmt(r.median_remaining_lease, (v) => `${Math.round(v)} years`)],
    ['Change over 3 years', (r) => fmt(r.change_3y_pct, (v) => `${v >= 0 ? '+' : '−'}${Math.abs(v)}%`)],
  ]

  return (
    <>
      <div className="cmp-pick">
        {[0, 1, 2].map((i) => (
          <div className="field" key={i}>
            <label htmlFor={`town-${i}`}><i className="dot" style={{ background: COLORS[i] }} /> {i < 2 ? `Town ${i + 1}` : 'Town 3 (optional)'}</label>
            <select id={`town-${i}`} className="inp" value={picked[i] || ''} onChange={(e) => setTown(i, e.target.value)} disabled={!opts || (i === 2 && picked.length < 2)}>
              {i === 2 && <option value="">None</option>}
              {opts?.towns.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
            </select>
          </div>
        ))}
        <div className="field">
          <label htmlFor="town-ft">Flat type</label>
          <select id="town-ft" className="inp" value={flatType} onChange={(e) => setFlatType(e.target.value)} disabled={!opts}>
            <option value="">All flat types</option>
            {opts?.flat_types.map((t) => <option key={t} value={t}>{flatLabel(t)}</option>)}
          </select>
        </div>
      </div>
      {dup && <p className="warn">Choose different towns to compare.</p>}
      {err && <p className="err" role="alert">{err}</p>}
      {rows && !dup && (
        <>
          <table className="tbl cmp">
            <thead><tr><th>{flatType ? flatLabel(flatType) + ' flats' : 'All flat types'}</th>{rows.map((r, i) => <th key={r.town} className="r"><i className="dot" style={{ background: COLORS[i] }} /> {titleCase(r.town)}</th>)}</tr></thead>
            <tbody>
              {lines.map(([label, f, note]) => (
                <tr key={label}><td>{label}{note && <span className="fine" style={{ display: 'block' }}>{note(rows[0])}</span>}</td>{rows.map((r) => <td key={r.town} className="r">{f(r)}</td>)}</tr>
              ))}
            </tbody>
          </table>
          {rows.some((r) => !r.enough_sales) && <p className="fine">Fewer than 20 sales in the last 12 months: figures are not shown because they would be unreliable.</p>}
          <h2 className="sec" style={{ marginTop: 34 }}><i className="dot" style={{ background: 'var(--lilac)' }} />Median resale price by quarter</h2>
          <HistoryChart rows={rows} />
          <p className="fine">Recorded HDB resale sales, {rows[0].history[0]?.[0]} to {rows[0].history.at(-1)?.[0]}. Quarters with fewer than 5 sales are left out.</p>
        </>
      )}
    </>
  )
}

function SavedTab({ ids }) {
  const [items, setItems] = useState(null)
  const [picked, setPicked] = useState(ids)
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    listSaved().then((xs) => {
      setItems(xs)
      setPicked((p) => (p.length >= 2 ? p : xs.slice(0, 2).map((x) => x.prediction_id)))
    }).catch((e) => setErr(e.message))
  }, [])
  useEffect(() => {
    if (picked.length < 2) { setRows(null); return }
    let live = true
    compareSaved(picked).then((r) => { if (live) setRows(r) }).catch((e) => { if (live) setErr(e.message) })
    return () => { live = false }
  }, [picked])

  if (items?.length < 2) {
    return (
      <div className="gate">
        <p className="serif" style={{ margin: 0 }}>Save at least two predictions to compare them side by side.</p>
        <a className="pill dark" href="#/predict">Predict a flat</a>
      </div>
    )
  }
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 3 ? [...p, id] : p))
  const years = rows ? [1, 3, 5, 10].filter((y) => rows.some((r) => r.future[String(y)])) : []
  const two = rows?.length === 2
  const diff = (a, b) => (a == null || b == null ? '—' : `${b - a >= 0 ? '+' : '−'}${sgd(Math.abs(b - a))}`)
  const money = [
    ['Estimated price today', (r) => r.estimated_price],
    ['Price per sqm', (r) => r.price_psm],
    ...years.map((y) => [`Predicted in ${y} ${y === 1 ? 'year' : 'years'}`, (r) => r.future[String(y)]?.predicted_price ?? null]),
  ]

  return (
    <>
      <p className="muted" style={{ marginTop: 0 }}>Choose two or three saved predictions.</p>
      <div className="chips" style={{ marginBottom: 26 }}>
        {items?.map((x) => (
          <button key={x.prediction_id} className="chip" aria-pressed={picked.includes(x.prediction_id)} onClick={() => toggle(x.prediction_id)}
            disabled={!picked.includes(x.prediction_id) && picked.length >= 3}>
            {x.label || `${titleCase(x.address)}, ${flatLabel(x.flat_type)}`}
          </button>
        ))}
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {rows && (
        <table className="tbl cmp">
          <thead>
            <tr><th />{rows.map((r, i) => <th key={r.prediction_id} className="r"><i className="dot" style={{ background: COLORS[i] }} /> {r.label || titleCase(r.address)}</th>)}{two && <th className="r">Difference</th>}</tr>
          </thead>
          <tbody>
            <tr><td>Flat</td>{rows.map((r) => <td key={r.prediction_id} className="r">{flatLabel(r.flat_type)}, {r.floor_area_sqm} sqm</td>)}{two && <td />}</tr>
            <tr><td>Storey</td>{rows.map((r) => <td key={r.prediction_id} className="r">{storeyLabel(r.storey_range)}</td>)}{two && <td />}</tr>
            <tr><td>Town</td>{rows.map((r) => <td key={r.prediction_id} className="r">{titleCase(r.town || '')}</td>)}{two && <td />}</tr>
            <tr><td>Lease left</td>{rows.map((r) => <td key={r.prediction_id} className="r">{Math.floor(r.remaining_lease_years)} years</td>)}{two && <td className="r">{Math.floor(rows[1].remaining_lease_years) - Math.floor(rows[0].remaining_lease_years)} years</td>}</tr>
            <tr><td>Nearest MRT</td>{rows.map((r) => <td key={r.prediction_id} className="r">{r.nearest_mrt ? `${r.nearest_mrt.replace(' MRT Station', '')}, ${r.dist_mrt_km} km` : '—'}</td>)}{two && <td />}</tr>
            {money.map(([label, f]) => (
              <tr key={label} className="num"><td>{label}</td>{rows.map((r) => <td key={r.prediction_id} className="r">{f(r) == null ? '—' : sgd(f(r))}</td>)}{two && <td className="r">{diff(f(rows[0]), f(rows[1]))}</td>}</tr>
            ))}
            <tr><td>90% range today</td>{rows.map((r) => <td key={r.prediction_id} className="r">{sgdK(r.lower_bound)}–{sgdK(r.upper_bound)}</td>)}{two && <td />}</tr>
            <tr><td>Biggest factor today</td>{rows.map((r) => <td key={r.prediction_id} className="r">{r.top_factors[0] ? `${r.top_factors[0].name} (${r.top_factors[0].effect_sgd >= 0 ? '+' : '−'}${sgdK(Math.abs(r.top_factors[0].effect_sgd))})` : '—'}</td>)}{two && <td />}</tr>
            <tr><td>Saved</td>{rows.map((r) => <td key={r.prediction_id} className="r">{dateLabel(r.saved_at)}</td>)}{two && <td />}</tr>
          </tbody>
        </table>
      )}
      {two && <p className="fine">Difference is the second column minus the first.</p>}
    </>
  )
}

export default function ComparePage({ user, tab, ids, onUpgrade }) {
  return (
    <div className="fo">
      <div className="fo-head">
        <div>
          <p className="crumb">Premium</p>
          <h1 className="serif d2">Compare</h1>
        </div>
        <div className="seg" role="group" aria-label="What to compare">
          <a className="segl" href="#/compare" aria-current={tab === 'towns' ? 'page' : undefined}>Towns</a>
          <a className="segl" href="#/compare/saved" aria-current={tab === 'saved' ? 'page' : undefined}>Saved predictions</a>
        </div>
      </div>
      {!user?.premium ? (
        <div className="gate">
          <p className="serif" style={{ margin: 0 }}>Comparing towns and saved predictions is part of Premium.</p>
          <div className="acts" style={{ marginTop: 0 }}>
            {!user && <a className="pill line" href="#/account">Log in</a>}
            <button className="pill dark" onClick={onUpgrade}>See Premium</button>
          </div>
        </div>
      ) : tab === 'saved' ? <SavedTab ids={ids} /> : <TownsTab />}
    </div>
  )
}
