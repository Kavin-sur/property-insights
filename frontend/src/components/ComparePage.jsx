import { useEffect, useState } from 'react'
import { site, getTowns, compareTowns, comparableFlats, compareSaved, sgd, sgdK, titleCase, flatLabel, storeyLabel, dateLabel } from '../api'

// series colours: blue, coral and green, checked to stay distinct for colour-blind viewers
const COLORS = ['var(--blue)', 'var(--alt)', '#1a9a74']
// The towns the user follows; with only one, its neighbours in the same region fill the second place.
function startTowns(followed) {
  const nearby = Object.values(site.town_regions).find((ts) => ts.includes(followed[0])) || []
  return [...new Set([...followed, ...nearby, ...site.towns])].slice(0, Math.min(3, Math.max(2, followed.length)))
}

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

function TownsTab({ followed }) {
  const [opts, setOpts] = useState(null)
  const [picked, setPicked] = useState(() => startTowns(followed))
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
    ['Sales in the latest 12 months', (r) => r.sales.toLocaleString()],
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
          {rows.some((r) => !r.enough_sales) && <p className="fine">Fewer than 20 sales in the latest 12 months: figures are not shown because they would be unreliable.</p>}
          <h2 className="sec" style={{ marginTop: 34 }}><i className="dot" style={{ background: 'var(--lilac)' }} />Median resale price by quarter</h2>
          <HistoryChart rows={rows} />
          <p className="fine">Recorded HDB resale sales, {rows[0].history[0]?.[0]} to {rows[0].history.at(-1)?.[0]}. Quarters with fewer than 5 sales are left out.</p>
        </>
      )}
    </>
  )
}

const YEAR_LABEL = (y) => (y === 0 ? 'Today' : `${y} ${y === 1 ? 'year' : 'years'}`)
const nameOf = (r) => r.label || titleCase(r.address)
const short = (t, n = 22) => (t.length > n ? t.slice(0, n - 1) + '…' : t)
const pct = (v) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}%`

// Today's estimate and every predicted year for one saved prediction, in order.
const pathOf = (r, years) => [
  { y: 0, p: r.estimated_price, lo: r.lower_bound, hi: r.upper_bound },
  ...years.filter((y) => r.future[String(y)]).map((y) => {
    const f = r.future[String(y)]
    return { y, p: f.predicted_price, lo: f.lower_bound, hi: f.upper_bound }
  }),
]

// Predicted price from today to the last available year, one line per flat, with its 90% range shaded.
// Hovering (or focusing) a year shows every flat's price for that year.
function FutureChart({ rows, years, showRange }) {
  const [hov, setHov] = useState(null)
  const W = 1240, H = 360, L = 72, R = 200, T = 18, B = 36
  const paths = rows.map((r) => pathOf(r, years))
  const xsYears = [0, ...years]
  const maxY = Math.max(...xsYears)
  const vals = paths.flat().flatMap((d) => (showRange ? [d.lo, d.hi] : [d.p]))
  const span = Math.max(...vals) - Math.min(...vals)
  const step = [25000, 50000, 100000, 200000].find((s) => span / s <= 6) || 250000
  const lo = Math.floor(Math.min(...vals) / step) * step, hi = Math.ceil(Math.max(...vals) / step) * step
  const X = (y) => L + (y / maxY) * (W - L - R)
  const Y = (v) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B)
  const ticks = []
  for (let v = lo; v <= hi; v += step) ticks.push(v)

  // end labels, pushed apart so they never overlap
  const ends = paths.map((d, i) => ({ i, y: Y(d.at(-1).p) })).sort((a, b) => a.y - b.y)
  for (let k = 1; k < ends.length; k++) ends[k].y = Math.max(ends[k].y, ends[k - 1].y + 38)
  const endY = Object.fromEntries(ends.map((e) => [e.i, e.y]))

  const tipLeft = hov === null ? 0 : (X(hov) / W) * 100
  return (
    <div className="cmp-chart" onMouseLeave={() => setHov(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="chart" role="img"
        aria-label={`Predicted price over time. ${rows.map((r, i) => `${nameOf(r)}: ${sgd(r.estimated_price)} today, ${sgd(paths[i].at(-1).p)} in ${paths[i].at(-1).y} years`).join('. ')}`}>
        {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 10} y={Y(v) + 4} className="ax" textAnchor="end">{sgdK(v)}</text></g>)}
        {xsYears.map((y) => <text key={y} x={X(y)} y={H - 10} className="ax" textAnchor="middle">{YEAR_LABEL(y)}</text>)}
        {showRange && paths.map((d, i) => (
          <path key={'b' + i} className="band" fill={COLORS[i]} fillOpacity="0.1"
            d={`M${d.map((p) => `${X(p.y)},${Y(p.hi)}`).join('L')}L${[...d].reverse().map((p) => `${X(p.y)},${Y(p.lo)}`).join('L')}Z`} />
        ))}
        {hov !== null && <line x1={X(hov)} x2={X(hov)} y1={T} y2={H - B} className="cross" />}
        {paths.map((d, i) => (
          <g key={'l' + i}>
            <polyline points={d.map((p) => `${X(p.y)},${Y(p.p)}`).join(' ')} fill="none" stroke={COLORS[i]} strokeWidth="2.4" strokeLinejoin="round" />
            {d.map((p) => <circle key={p.y} cx={X(p.y)} cy={Y(p.p)} r={hov === p.y ? 6.5 : 4.5} fill={COLORS[i]} stroke="#fff" strokeWidth="2" />)}
            <text x={X(d.at(-1).y) + 14} y={endY[i] - 2} className="dl" style={{ fill: 'var(--ink)' }}>{short(nameOf(rows[i]))}</text>
            <text x={X(d.at(-1).y) + 14} y={endY[i] + 15} className="ax">{sgd(d.at(-1).p)}</text>
          </g>
        ))}
        <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
        {xsYears.map((y, k) => {
          const a = k === 0 ? L - 20 : (X(xsYears[k - 1]) + X(y)) / 2
          const z = k === xsYears.length - 1 ? W - R + 20 : (X(y) + X(xsYears[k + 1])) / 2
          return (
          <rect key={'h' + y} x={a} y={T} width={z - a} height={H - T - B} fill="transparent"
            tabIndex={0} aria-label={`${YEAR_LABEL(y)}: ${rows.map((r, i) => `${nameOf(r)} ${sgd(paths[i].find((p) => p.y === y)?.p ?? 0)}`).join(', ')}`}
            onMouseEnter={() => setHov(y)} onFocus={() => setHov(y)} onBlur={() => setHov(null)} />
          )
        })}
      </svg>
      {hov !== null && (
        <div className="cmp-tip" style={{ left: `${tipLeft}%`, transform: `translateX(${tipLeft > 60 ? '-104%' : '4%'})` }}>
          <b>{hov === 0 ? 'Today' : `In ${YEAR_LABEL(hov)}`}</b>
          {rows.map((r, i) => {
            const p = paths[i].find((d) => d.y === hov)
            return p && (
              <div key={r.prediction_id} className="cmp-tip-row">
                <i className="dot" style={{ background: COLORS[i] }} />
                <span>{short(nameOf(r), 26)}</span>
                <span className="v">{sgd(p.p)}</span>
                <span className="rg">{sgdK(p.lo)}–{sgdK(p.hi)}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// One card per flat: today's price, the furthest prediction, growth, and what it does best.
function GlanceCards({ rows, lastY }) {
  const gain = (r) => (r.future[String(lastY)] ? (r.future[String(lastY)].predicted_price / r.estimated_price - 1) * 100 : null)
  const win = (f, better) => {
    const v = rows.map(f)
    if (v.some((x) => x == null)) return -1
    const top = better === 'low' ? Math.min(...v) : Math.max(...v)
    return v.filter((x) => x === top).length === 1 ? v.indexOf(top) : -1
  }
  // only call out a gain that is clearly bigger: at least 1 percentage point ahead of the next flat
  const gainWin = () => {
    const g = rows.map(gain)
    if (g.some((x) => x == null)) return -1
    const order = [...g].sort((a, b) => b - a)
    return order[0] - order[1] >= 1 ? g.indexOf(order[0]) : -1
  }
  const badges = [
    [win((r) => r.estimated_price, 'low'), 'Lowest price today'],
    [gainWin(), 'Biggest predicted gain'],
    [win((r) => r.price_psm, 'low'), 'Lowest price per sqm'],
    [win((r) => Math.floor(r.remaining_lease_years), 'high'), 'Most lease left'],
    [win((r) => r.dist_mrt_km, 'low'), 'Nearest MRT'],
  ]
  return (
    <div className="glance" style={{ gridTemplateColumns: `repeat(${rows.length}, 1fr)` }}>
      {rows.map((r, i) => {
        const g = gain(r)
        const f = r.future[String(lastY)]
        const yearly = g == null ? null : (Math.pow(1 + g / 100, 1 / lastY) - 1) * 100
        return (
          <div key={r.prediction_id} className="glance-card" style={{ borderTopColor: COLORS[i] }}>
            <p className="glance-name"><i className="dot" style={{ background: COLORS[i] }} />{nameOf(r)}</p>
            <p className="fine" style={{ margin: '2px 0 14px' }}>{flatLabel(r.flat_type)}, {r.floor_area_sqm} sqm · {titleCase(r.town || '')}</p>
            <div className="glance-figs">
              <div><span>Today</span><b>{sgdK(r.estimated_price)}</b></div>
              {f && <div><span>In {YEAR_LABEL(lastY)}</span><b>{sgdK(f.predicted_price)}</b></div>}
            </div>
            {g != null && (
              <p className={`glance-gain ${g >= 0 ? 'up' : 'dn'}`}>{pct(g)} <span>about {pct(yearly)} a year</span></p>
            )}
            <div className="badges">
              {badges.filter(([w]) => w === i).map(([, t]) => <span key={t} className="badge">{t}</span>)}
            </div>
          </div>
        )
      })}
    </div>
  )
}

// The three factors that move each flat's price most, as bars on a shared scale.
function FactorBars({ rows }) {
  const max = Math.max(1, ...rows.flatMap((r) => r.top_factors.map((f) => Math.abs(f.effect_sgd))))
  return (
    <div className="glance" style={{ gridTemplateColumns: `repeat(${rows.length}, 1fr)`, gap: 32 }}>
      {rows.map((r, i) => (
        <div key={r.prediction_id}>
          <p className="glance-name" style={{ fontSize: 15 }}><i className="dot" style={{ background: COLORS[i] }} />{short(nameOf(r), 30)}</p>
          <ul className="fbars">
            {r.top_factors.map((f) => (
              <li key={f.name}>
                <div className="fb-top"><span>{f.name}</span><b>{f.effect_sgd >= 0 ? '+' : '−'}{sgdK(Math.abs(f.effect_sgd))}</b></div>
                <div className="fb-track"><span className="fb-mid" /><span className={`fb-bar ${f.effect_sgd >= 0 ? 'up' : 'dn'}`} style={{ width: `calc(${(Math.abs(f.effect_sgd) / max) * 50}% - 2px)` }} /></div>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}

// A one-line takeaway in words, so the comparison can be understood without reading every number.
function Takeaway({ rows, lastY }) {
  const end = (r) => r.future[String(lastY)]?.predicted_price
  if (rows.length === 2) {
    const [a, b] = rows
    const cheap = a.estimated_price <= b.estimated_price ? a : b
    const dear = cheap === a ? b : a
    const gapNow = dear.estimated_price - cheap.estimated_price
    if (end(a) == null || end(b) == null) return null
    const gapLater = end(dear) - end(cheap)
    const trend = Math.abs(gapLater) < 1000 ? 'about the same price'
      : gapLater > 0 ? `${sgd(gapLater)} apart, ${gapLater > gapNow ? 'a wider' : 'a narrower'} gap`
        : `${sgd(-gapLater)} more for ${nameOf(cheap)}, which overtakes it`
    return (
      <p className="takeaway"><b>{nameOf(cheap)}</b> is {sgd(gapNow)} cheaper today than <b>{nameOf(dear)}</b>. In {YEAR_LABEL(lastY)} they are predicted to be {trend}.</p>
    )
  }
  const now = rows.map((r) => r.estimated_price), later = rows.map(end)
  if (later.some((x) => x == null)) return null
  return (
    <p className="takeaway">Today these flats range from <b>{sgd(Math.min(...now))}</b> to <b>{sgd(Math.max(...now))}</b>. In {YEAR_LABEL(lastY)} they are predicted to range from <b>{sgd(Math.min(...later))}</b> to <b>{sgd(Math.max(...later))}</b>.</p>
  )
}

function SavedTab({ ids }) {
  const [items, setItems] = useState(null)
  const [picked, setPicked] = useState(ids)
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)
  const [rangeChoice, setRangeChoice] = useState(null)

  useEffect(() => {
    comparableFlats().then((xs) => {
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
        <p className="serif" style={{ margin: 0 }}>Save two predictions, or add two flats to My properties, to compare them side by side.</p>
        <a className="pill dark" href="#/predict">Predict a flat</a>
      </div>
    )
  }
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 3 ? [...p, id] : p))
  const years = rows ? site.horizons.filter((y) => rows.some((r) => r.future[String(y)])) : []
  const lastY = years.at(-1)
  // ranges start on for two flats and off for three, where the shaded areas overlap too much to read
  const showRange = rangeChoice ?? (rows?.length ?? 0) < 3
  const two = rows?.length === 2
  const diff = (a, b) => (a == null || b == null ? '—' : `${b - a >= 0 ? '+' : '−'}${sgd(Math.abs(b - a))}`)
  // the strongest value on a row gets a tint: lowest price, biggest value elsewhere
  const best = (vals, better) => {
    if (vals.some((v) => v == null)) return -1
    const top = better === 'low' ? Math.min(...vals) : Math.max(...vals)
    return vals.filter((v) => v === top).length === 1 ? vals.indexOf(top) : -1
  }
  const growth = (r, y) => (r.future[String(y)] ? (r.future[String(y)].predicted_price / r.estimated_price - 1) * 100 : null)
  const cell = (r, i, w, content) => <td key={r.prediction_id} className={`r${i === w ? ' win' : ''}`}>{content}</td>

  return (
    <>
      <p className="muted" style={{ marginTop: 0 }}>Choose two or three flats.</p>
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
        <>
          <Takeaway rows={rows} lastY={lastY} />
          <GlanceCards rows={rows} lastY={lastY} />

          <div className="cmp-head">
            <h2 className="sec" style={{ margin: 0 }}><i className="dot" style={{ background: 'var(--lilac)' }} />Predicted price over time</h2>
            <label className="cmp-toggle"><input type="checkbox" checked={showRange} onChange={(e) => setRangeChoice(e.target.checked)} /> Show 90% ranges</label>
          </div>
          <div className="cmp-scroll"><FutureChart rows={rows} years={years} showRange={showRange} /></div>
          <p className="fine">Hover over a year to see every flat’s price and its 90% range. {showRange ? 'Shaded areas are the 90% ranges: they widen further ahead because the future is less certain.' : 'Tick “Show 90% ranges” to shade how sure each prediction is.'}</p>

          <h2 className="sec" style={{ marginTop: 34 }}><i className="dot" style={{ background: 'var(--mint)' }} />What moves each price most</h2>
          <FactorBars rows={rows} />

          <h2 className="sec" style={{ marginTop: 34 }}><i className="dot" style={{ background: 'var(--sun)' }} />Side by side</h2>
          <div className="cmp-scroll">
          <table className="tbl cmp">
            <thead>
              <tr><th />{rows.map((r, i) => <th key={r.prediction_id} className="r"><i className="dot" style={{ background: COLORS[i] }} /> {nameOf(r)}</th>)}{two && <th className="r">Difference</th>}</tr>
            </thead>
            <tbody>
              <tr className="grp"><td colSpan={rows.length + 1 + (two ? 1 : 0)}>The flat</td></tr>
              <tr><td>Flat</td>{rows.map((r) => <td key={r.prediction_id} className="r">{flatLabel(r.flat_type)}, {r.floor_area_sqm} sqm</td>)}{two && <td className="r">{diff(rows[0].floor_area_sqm, rows[1].floor_area_sqm).replace('S$', '')} sqm</td>}</tr>
              <tr><td>Storey</td>{rows.map((r) => <td key={r.prediction_id} className="r">{storeyLabel(r.storey_range)}</td>)}{two && <td />}</tr>
              <tr><td>Town</td>{rows.map((r) => <td key={r.prediction_id} className="r">{titleCase(r.town || '')}</td>)}{two && <td />}</tr>
              <tr><td>Lease left</td>{(() => { const w = best(rows.map((r) => Math.floor(r.remaining_lease_years)), 'high'); return rows.map((r, i) => cell(r, i, w, `${Math.floor(r.remaining_lease_years)} years`)) })()}{two && <td className="r">{Math.floor(rows[1].remaining_lease_years) - Math.floor(rows[0].remaining_lease_years)} years</td>}</tr>
              <tr><td>Nearest MRT</td>{(() => { const w = best(rows.map((r) => r.dist_mrt_km), 'low'); return rows.map((r, i) => cell(r, i, w, r.nearest_mrt ? `${r.nearest_mrt.replace(' MRT Station', '')}, ${r.dist_mrt_km} km` : '—')) })()}{two && <td />}</tr>

              <tr className="grp"><td colSpan={rows.length + 1 + (two ? 1 : 0)}>Price today</td></tr>
              <tr className="num"><td>Estimated price</td>{(() => { const w = best(rows.map((r) => r.estimated_price), 'low'); return rows.map((r, i) => cell(r, i, w, sgd(r.estimated_price))) })()}{two && <td className="r">{diff(rows[0].estimated_price, rows[1].estimated_price)}</td>}</tr>
              <tr><td>90% range</td>{rows.map((r) => <td key={r.prediction_id} className="r">{sgdK(r.lower_bound)}–{sgdK(r.upper_bound)}</td>)}{two && <td />}</tr>
              <tr><td>Price per sqm</td>{(() => { const w = best(rows.map((r) => r.price_psm), 'low'); return rows.map((r, i) => cell(r, i, w, sgd(r.price_psm))) })()}{two && <td className="r">{diff(rows[0].price_psm, rows[1].price_psm)}</td>}</tr>

              <tr className="grp"><td colSpan={rows.length + 1 + (two ? 1 : 0)}>Predicted prices</td></tr>
              {years.map((y) => {
                return (
                  <tr key={y} className="num">
                    <td>In {YEAR_LABEL(y)}</td>
                    {rows.map((r, i) => {
                      const f = r.future[String(y)]
                      return cell(r, i, -1, f ? <>{sgd(f.predicted_price)}<span className={`chg ${growth(r, y) >= 0 ? 'up' : 'dn'}`}>{pct(growth(r, y))}</span></> : '—')
                    })}
                    {two && <td className="r">{diff(rows[0].future[String(y)]?.predicted_price, rows[1].future[String(y)]?.predicted_price)}</td>}
                  </tr>
                )
              })}
              <tr><td>Predicted on</td>{rows.map((r) => <td key={r.prediction_id} className="r">{dateLabel(r.created_at)}</td>)}{two && <td />}</tr>
            </tbody>
          </table>
          </div>
          <p className="fine">Shaded cells show the lowest price, the lowest price per sqm, the most lease left and the nearest MRT. Percentages under predicted prices are the change from today’s estimate.{two && ' Difference is the second flat minus the first.'}</p>
        </>
      )}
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
          <a className="segl" href="#/compare/saved" aria-current={tab === 'saved' ? 'page' : undefined}>Your flats</a>
        </div>
      </div>
      {!user?.premium ? (
        <div className="gate">
          <p className="serif" style={{ margin: 0 }}>Comparing towns and your flats is part of Premium.</p>
          <div className="acts" style={{ marginTop: 0 }}>
            <button className="pill dark" onClick={onUpgrade}>See Premium</button>
          </div>
        </div>
      ) : tab === 'saved' ? <SavedTab ids={ids} /> : <TownsTab followed={user.profile?.towns || []} />}
    </div>
  )
}
