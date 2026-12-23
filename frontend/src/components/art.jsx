// Product illustrations for the home page and notes. Each one draws real model output passed in as props.
import { site, sgd, sgdK, flatLabel } from '../api'

const scale = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0)

function priceTicks(lo, hi) {
  const step = [50000, 100000, 250000].find((s) => (hi - lo) / s <= 5) || 500000
  const out = []
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v)
  return out
}

// Today and four horizons, one line per scenario, with the 90% band of the first scenario.
export function MiniTimeline({ today, series, height = 220, showLegend = false }) {
  const W = 472, H = height, L = 66, R = 16, T = 12, B = 28
  const all = series.flatMap((s) => s.points.flatMap((p) => [p.lower_bound, p.upper_bound])).concat(today)
  const lo = Math.floor(Math.min(...all) / 100000) * 100000
  const hi = Math.ceil(Math.max(...all) / 100000) * 100000
  const X = scale(0, Math.max(...site.horizons), L, W - R)
  const Y = scale(lo, hi, H - B, T)
  const first = [{ years: 0, predicted_price: today, lower_bound: today, upper_bound: today }, ...series[0].points]
  const band = first.map((p) => `${X(p.years)},${Y(p.upper_bound)}`).concat([...first].reverse().map((p) => `${X(p.years)},${Y(p.lower_bound)}`)).join(' ')
  const label = series.map((s) => `${s.name}: ${s.points.map((p) => `${p.years} years ${sgd(p.predicted_price)}`).join(', ')}`).join('. ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="art-chart" role="img" aria-label={`Predicted price from ${sgd(today)} today. ${label}.`}>
      {priceTicks(lo, hi).map((v) => (
        <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="g" /><text x={L - 8} y={Y(v) + 4} className="ax" textAnchor="end">{sgdK(v)}</text></g>
      ))}
      <polygon points={band} className="band" />
      {series.map((s) => {
        const pts = [{ years: 0, predicted_price: today }, ...s.points]
        return (
          <g key={s.name}>
            <polyline points={pts.map((p) => `${X(p.years)},${Y(p.predicted_price)}`).join(' ')} fill="none" stroke={s.color} strokeWidth="2.25" />
            {s.points.map((p) => <circle key={p.years} cx={X(p.years)} cy={Y(p.predicted_price)} r="4.5" fill={s.color} stroke="#fff" strokeWidth="2" />)}
          </g>
        )
      })}
      <circle cx={X(0)} cy={Y(today)} r="5" className="now" />
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
      {[[0, 'Today'], ...site.horizons.map((y) => [y, `${y}y`])].map(([y, t]) => <text key={y} x={X(y)} y={H - 8} className="ax" textAnchor="middle">{t}</text>)}
      {showLegend && series.map((s, i) => (
        <g key={s.name} transform={`translate(${L + i * 150},${T + 4})`}><rect width="14" height="3" y="-4" fill={s.color} /><text x="20" y="0" className="ax">{s.name}</text></g>
      ))}
    </svg>
  )
}

// The form after a block is chosen: only what exists there can be picked.
export function BlockArt({ block }) {
  const types = block.all_flat_types
  const up = block.upcoming_mrt[0]
  return (
    <div className="art-block" aria-label={`Form for ${block.address}: flat types ${Object.keys(block.flat_types).join(', ')}; storeys up to ${block.highest_floor_recorded}`}>
      <p className="ab-k">Flat type</p>
      <div className="ab-chips">
        {types.map((t) => <span key={t} className={block.flat_types[t] ? 'on' : 'off'}>{flatLabel(t)}</span>)}
      </div>
      <p className="ab-k">Storey</p>
      <div className="ab-chips">
        {block.storey_ranges.map((r) => <span key={r} className="on">{r.split(' TO ').map(Number).join('–')}</span>)}
        <span className="off">{Number(block.storey_ranges.at(-1).split(' TO ')[1]) + 1}+</span>
      </div>
      <div className="ab-mrt">
        <span><b>Today</b>{block.dist_mrt_km.toFixed(2)} km to {block.nearest_mrt.replace(' MRT Station', '')}</span>
        {up && <span><b>{up.opens}</b>{up.dist_km.toFixed(2)} km to {up.name} ({up.line})</span>}
      </div>
    </div>
  )
}

// Value of one flat at today's market level for different remaining leases (valuation model).
export function LeaseArt({ curve }) {
  const W = 472, H = 220, L = 66, R = 16, T = 14, B = 30
  const ys = curve.map((c) => c[0]), vs = curve.map((c) => c[1])
  const lo = Math.floor(Math.min(...vs) / 100000) * 100000, hi = Math.ceil(Math.max(...vs) / 100000) * 100000
  const X = scale(Math.max(...ys), Math.min(...ys), L, W - R)
  const Y = scale(lo, hi, H - B, T)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="art-chart" role="img"
      aria-label={`Value with ${ys[0]} years of lease ${sgd(vs[0])}, falling to ${sgd(vs.at(-1))} with ${ys.at(-1)} years`}>
      {priceTicks(lo, hi).map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="g" /><text x={L - 8} y={Y(v) + 4} className="ax" textAnchor="end">{sgdK(v)}</text></g>)}
      <polyline points={curve.map(([y, v]) => `${X(y)},${Y(v)}`).join(' ')} fill="none" stroke="var(--ink)" strokeWidth="2.25" />
      {curve.map(([y, v]) => <circle key={y} cx={X(y)} cy={Y(v)} r="3" fill="var(--ink)" />)}
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
      {ys.filter((y) => y % 10 === 5).map((y) => <text key={y} x={X(y)} y={H - 10} className="ax" textAnchor="middle">{y} yrs</text>)}
    </svg>
  )
}

// Recorded HDB Resale Price Index with the baseline forecast and its band.
export function IndexArt({ data }) {
  const W = 472, H = 220, L = 40, R = 12, T = 12, B = 28
  const hist = data.history.slice(-75), fc = data.forecast.slice(0, 20) // about 19 years back, 5 ahead
  const qx = (q) => +q.slice(0, 4) + (+q.slice(-1) - 1) / 4
  const vals = [...hist.map((h) => h[1]), ...fc.flatMap((f) => [f[2], f[3]])]
  const lo = Math.floor(Math.min(...vals) / 50) * 50, hi = Math.ceil(Math.max(...vals) / 50) * 50
  const X = scale(qx(hist[0][0]), qx(fc.at(-1)[0]), L, W - R)
  const Y = scale(lo, hi, H - B, T)
  const last = hist.at(-1)
  const band = [last, ...fc].map((p) => `${X(qx(p[0]))},${Y(p[3] ?? p[1])}`).concat([...fc].reverse().map((p) => `${X(qx(p[0]))},${Y(p[2])}`), `${X(qx(last[0]))},${Y(last[1])}`).join(' ')
  const years = []
  for (let y = Math.ceil(qx(hist[0][0]) / 5) * 5; y <= qx(fc.at(-1)[0]); y += 5) years.push(y)
  const ticks = []
  for (let v = lo; v <= hi; v += 50) ticks.push(v)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="art-chart" role="img" aria-label={`HDB Resale Price Index since ${hist[0][0].slice(0, 4)} and the baseline forecast for the next five years`}>
      {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="g" /><text x={L - 6} y={Y(v) + 4} className="ax" textAnchor="end">{v}</text></g>)}
      <polygon points={band} className="band" />
      <polyline points={hist.map((h) => `${X(qx(h[0]))},${Y(h[1])}`).join(' ')} fill="none" stroke="var(--ink)" strokeWidth="2" />
      <polyline points={[last, ...fc].map((p) => `${X(qx(p[0]))},${Y(p[1])}`).join(' ')} fill="none" stroke="var(--blue)" strokeWidth="2.25" strokeDasharray="6 4" />
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
      {years.map((y) => <text key={y} x={X(y)} y={H - 9} className="ax" textAnchor="middle">{y}</text>)}
    </svg>
  )
}

// A block and the stations around it, today and once announced stations open. Distances beyond the frame are
// drawn shortened (dashed) but labelled with the true distance.
export function MrtArt({ block }) {
  const W = 472, H = 220
  const up = block.upcoming_mrt
  const cx = 236, cy = 104, k = 190                    // 1 km = 190 px
  const shown = Math.min(block.dist_mrt_km, 0.95)
  const ox = cx - shown * k * 0.94, oy = cy + shown * k * 0.34
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="art-chart" role="img"
      aria-label={`${block.address} is ${block.dist_mrt_km} km from ${block.nearest_mrt} today${up[0] ? `; ${up[0].name} opens ${up[0].opens}, ${up[0].dist_km} km away` : ''}`}>
      <circle cx={cx} cy={cy} r={0.5 * k} className="ring" />
      <text x={cx} y={cy - 0.5 * k + 14} className="ax" textAnchor="middle">500 m</text>
      <line x1={cx} y1={cy} x2={ox} y2={oy} className="link dim" />
      <circle cx={ox} cy={oy} r="7" fill="var(--ink3)" stroke="#fff" strokeWidth="3" />
      <text x={ox - 4} y={oy + 24} className="ax">{block.nearest_mrt.replace(' MRT Station', '')}, {block.dist_mrt_km.toFixed(2)} km today</text>
      {up[0] && (
        <g>
          <line x1={cx} y1={cy} x2={cx + up[0].dist_km * k} y2={cy} className="link" />
          <circle cx={cx + up[0].dist_km * k} cy={cy} r="9" fill="var(--blue)" stroke="#fff" strokeWidth="3" />
          <text x={cx + up[0].dist_km * k - 40} y={cy + 30} className="lbl">{up[0].name}</text>
          <text x={cx + up[0].dist_km * k - 40} y={cy + 46} className="ax">opens {up[0].opens}, {up[0].dist_km.toFixed(2)} km</text>
        </g>
      )}
      <rect x={cx - 9} y={cy - 9} width="18" height="18" rx="2" fill="var(--ink)" />
      <text x={cx} y={cy - 18} className="lbl" textAnchor="middle">Blk {block.address.split(' ')[0]}</text>
    </svg>
  )
}

// The picture at the top of each note.
export function NoteArt({ note, ex, block, outlook }) {
  if (note.art === 'index') return outlook ? <IndexArt data={outlook} /> : null
  if (note.art === 'mrt') return block ? <MrtArt block={block} /> : null
  if (note.art === 'lease') return ex ? <LeaseArt curve={ex.lease_curve} /> : null
  return null
}
