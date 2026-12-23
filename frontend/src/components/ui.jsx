import { useId, useRef, useState } from 'react'
import { site, sgd, sgdK } from '../api'

export const LockIcon = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
    <rect x="2" y="5.5" width="8" height="5.5" rx="1.2" /><path d="M4 5.5V4a2 2 0 0 1 4 0v1.5" />
  </svg>
)

export const Logo = ({ href = '#/', ...rest }) => (
  <a className="logo" href={href} aria-label="Property Insights, home" {...rest}>
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <path d="M13 1 L25 11 V25 H1 V11 Z" fill="var(--ink)" /><rect x="5" y="13" width="7" height="7" fill="var(--sun)" /><rect x="14" y="13" width="7" height="7" fill="var(--coral)" />
    </svg>
    <span><b>property</b>insights</span>
  </a>
)

// Line drawing of HDB blocks for the yellow panel.
export function HdbArt() {
  const winA = []
  for (let r = 0; r < 8; r++) for (let c = 0; c < 5; c++) winA.push(<rect key={`a${r}${c}`} x={88 + c * 30} y={88 + r * 26} width="16" height="12" />)
  const winB = []
  for (let r = 0; r < 7; r++) {
    winB.push(<line key={`l${r}`} x1="262" y1={150 + r * 24} x2="458" y2={150 + r * 24} />)
    for (let c = 0; c < 5; c++) winB.push(<rect key={`b${r}${c}`} x={282 + c * 36} y={134 + r * 24} width="14" height="10" />)
  }
  return (
    <svg viewBox="0 0 560 380" className="art" aria-hidden="true">
      <g fill="none" stroke="#000" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <line x1="10" y1="350" x2="550" y2="350" />
        <rect x="70" y="70" width="170" height="250" /><rect x="125" y="46" width="60" height="24" />{winA}
        {[70, 112, 155, 198, 240].map((x) => <line key={x} x1={x} y1="320" x2={x} y2="350" />)}
        <rect x="262" y="130" width="196" height="190" />{winB}
        {[262, 327, 393, 458].map((x) => <line key={x} x1={x} y1="320" x2={x} y2="350" />)}
        <circle cx="500" cy="268" r="34" /><line x1="500" y1="302" x2="500" y2="350" />
        <circle cx="34" cy="300" r="20" /><line x1="34" y1="320" x2="34" y2="350" />
      </g>
      <g fill="#000">
        <path d="M430 40 L437 63 L460 70 L437 77 L430 100 L423 77 L400 70 L423 63 Z" />
        <path d="M492 120 L496 132 L508 136 L496 140 L492 152 L488 140 L476 136 L488 132 Z" />
        <path d="M300 64 L303 74 L313 77 L303 80 L300 90 L297 80 L287 77 L297 74 Z" />
      </g>
    </svg>
  )
}

// Diverging bars: blue raises the price, red lowers it. Text always carries the sign, so colour is not needed to read it.
// A small (i) button; its short explanation shows on hover, on keyboard focus or on tap. Escape hides it.
export function InfoTip({ text, label }) {
  const id = useId()
  return (
    <span className="itip">
      <button type="button" className="itip-btn" aria-label={`What “${label}” means`} aria-describedby={id}
        onKeyDown={(e) => { if (e.key === 'Escape') e.currentTarget.blur() }}>
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.3" /><path d="M7 6.2v3.6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /><circle cx="7" cy="4.2" r=".85" fill="currentColor" /></svg>
      </button>
      <span role="tooltip" id={id} className="itip-box">{text}</span>
    </span>
  )
}

// round: show amounts to the nearest S$1,000 (easier to read than exact SHAP dollars)
// info: optional function giving a short explanation for a factor, shown by an (i) icon
export function FactorBars({ items, max, details = true, round = false, info }) {
  const shown = items.filter((f) => Math.abs(f.effect_sgd) >= 500)
  const m = max || Math.max(...shown.map((f) => Math.abs(f.effect_sgd)), 1)
  if (!shown.length) return <p className="muted">No factor changes the price by more than S$500.</p>
  return (
    <ul className="fbars">
      {shown.map((f) => {
        const up = f.effect_sgd >= 0
        return (
          <li key={f.name}>
            <div className="fb-top"><span>{f.name}{info && info(f) && <InfoTip text={info(f)} label={f.name} />}</span><b>{up ? '+' : '−'}{sgd(round ? Math.round(Math.abs(f.effect_sgd) / 1000) * 1000 : Math.abs(f.effect_sgd))}</b></div>
            <div className="fb-track" aria-hidden="true"><div className="fb-mid" /><div className={`fb-bar ${up ? 'up' : 'dn'}`} style={{ width: `${(Math.abs(f.effect_sgd) / m) * 50}%` }} /></div>
            {details && f.detail && <p>{f.detail}</p>}
          </li>
        )
      })}
    </ul>
  )
}

const niceStep = (span) => [25000, 50000, 100000, 200000, 250000, 500000].find((s) => span / s <= 6) || 1000000

// Timeline from today to 10 years: one dashed line and range band per scenario, with hover tooltips.
// lockedFrom: the first year shown as locked (5 on the Free plan), or null when nothing is locked
export function Timeline({ today, series, width = 640, height = 280, lockedFrom = null, onUnlock, lockLabel = 'Premium' }) {
  const wrap = useRef(null)
  const [tip, setTip] = useState(null)
  const W = width, H = height, L = 64, R = lockedFrom ? 64 : 150, T = 14, B = 34
  const pts = series.flatMap((s) => s.points.flatMap((p) => [p.lower_bound, p.upper_bound]))
  const a = Math.min(today, ...pts), b = Math.max(today, ...pts)
  const END = Math.max(...site.horizons)
  const step = niceStep(b - a)
  const lo = Math.floor(a / step) * step, hi = Math.ceil(b / step) * step
  const X = (y) => L + (y / END) * (W - L - R)
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B)
  const grid = []
  for (let v = lo; v <= hi + 1; v += step) grid.push(v)
  // line-end names, moved apart when two lines finish close together
  const ends = series.map((s) => Y(s.points.at(-1).predicted_price))
  if (ends.length === 2 && Math.abs(ends[0] - ends[1]) < 20) {
    const mid = (ends[0] + ends[1]) / 2, up = ends[0] <= ends[1] ? 0 : 1
    ends[up] = mid - 10
    ends[1 - up] = mid + 10
  }
  const show = (e, label, p) => {
    const box = wrap.current.getBoundingClientRect()
    setTip({ x: e.clientX - box.left, y: e.clientY - box.top, label, p })
  }
  return (
    <div ref={wrap} style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="chart" role="img"
        aria-label={`Predicted price over the next years. ${series.map((s) => s.name + ': ' + s.points.map((p) => `${p.years} years ${sgd(p.predicted_price)}`).join(', ')).join('. ')}`}>
        {grid.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 10} y={Y(v) + 4} className="ax" textAnchor="end">{sgdK(v)}</text></g>)}
        {[[0, 'Today'], ...site.horizons.map((y) => [y, y === 1 ? '1 yr' : `${y} yrs`])].map(([x, l]) => (
          <g key={x}><text x={X(x)} y={H - B + 20} className="ax" textAnchor="middle">{l}</text><line x1={X(x)} x2={X(x)} y1={H - B} y2={H - B + 5} stroke="#000" /></g>
        ))}
        {series.map((s) => {
          const ps = [{ years: 0, predicted_price: today, lower_bound: today, upper_bound: today }, ...s.points]
          const top = ps.map((p) => `${X(p.years)},${Y(p.upper_bound)}`).join(' ')
          const bot = [...ps].reverse().map((p) => `${X(p.years)},${Y(p.lower_bound)}`).join(' ')
          return <polygon key={s.name + 'b'} points={`${top} ${bot}`} fill={s.band} opacity=".55" className="band" />
        })}
        {series.map((s, i) => {
          const ps = [{ years: 0, predicted_price: today }, ...s.points]
          const last = ps[ps.length - 1]
          return (
            <g key={s.name}>
              <polyline points={ps.map((p) => `${X(p.years)},${Y(p.predicted_price)}`).join(' ')} fill="none" stroke={s.color} strokeWidth="2.5" className="draw" />
              {s.points.map((p) => (
                <circle key={p.years} cx={X(p.years)} cy={Y(p.predicted_price)} r="6" fill={s.color} stroke="#fff" strokeWidth="2"
                  onMouseMove={(e) => show(e, s.name, p)} onMouseLeave={() => setTip(null)} style={{ cursor: 'default' }} />
              ))}
              {!lockedFrom && <text x={X(last.years) + 12} y={ends[i] + 5} className="dl">{s.name}</text>}
            </g>
          )
        })}
        <circle cx={X(0)} cy={Y(today)} r="6.5" fill="#000" stroke="#fff" strokeWidth="2" />
        {lockedFrom && (
          <g>
            <rect x={X(lockedFrom) - 12} y={T} width={X(END) - X(lockedFrom) + 24} height={H - B - T} fill="#fff" opacity=".28" rx="10" />
            {[lockedFrom, END].filter((y, i, a) => a.indexOf(y) === i).map((y) => <line key={y} x1={X(y)} x2={X(y)} y1={T} y2={H - B} stroke="#000" strokeDasharray="3 4" opacity=".35" />)}
            <g transform={`translate(${(X(lockedFrom) + X(END)) / 2 - (lockLabel.length > 8 ? 62 : 46)},${(T + H - B) / 2 - 16})`} style={{ cursor: onUnlock ? 'pointer' : 'default' }} onClick={onUnlock}>
              <rect width={lockLabel.length > 8 ? 124 : 92} height="30" rx="15" fill="var(--coral)" /><text x={lockLabel.length > 8 ? 62 : 46} y="20" textAnchor="middle" className="dl">{lockLabel}</text>
            </g>
          </g>
        )}
        <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
      </svg>
      {tip && (
        <div className="tip" style={{ left: tip.x, top: tip.y }}>
          {tip.label}, {tip.p.years} {tip.p.years === 1 ? 'year' : 'years'}: <b>{sgd(tip.p.predicted_price)}</b><br />
          <span style={{ opacity: .8 }}>90% range {sgdK(tip.p.lower_bound)}–{sgdK(tip.p.upper_bound)}</span>
        </div>
      )}
    </div>
  )
}

// National HDB Resale Price Index: recorded history (black) and the scenario forecast (dashed, with band).
export function IndexChart({ data, alt }) {
  const W = 1240, H = 300, L = 44, R = 16, T = 10, B = 28
  if (!data) return null
  const hist = data.history, fc = data.forecast, fc2 = alt?.forecast
  const all = [...hist.map((h) => h[1]), ...fc.flatMap((f) => [f[2], f[3]]), ...(fc2 ? fc2.flatMap((f) => [f[2], f[3]]) : [])]
  const lo = Math.floor(Math.min(...all) / 20) * 20, hi = Math.ceil(Math.max(...all) / 20) * 20
  const qx = (q) => +q.slice(0, 4) + (+q.slice(-1) - 1) / 4
  const x0 = qx(hist[0][0]), x1 = qx(fc[fc.length - 1][0])
  const X = (q) => L + ((qx(q) - x0) / (x1 - x0)) * (W - L - R)
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B)
  const last = hist[hist.length - 1]
  const band = (f) => `${[last, ...f].map((p) => `${X(p[0])},${Y(p[3] ?? p[1])}`).join(' ')} ${[...f].reverse().map((p) => `${X(p[0])},${Y(p[2])}`).join(' ')} ${X(last[0])},${Y(last[1])}`
  const years = []
  for (let y = Math.ceil(x0 / 5) * 5; y <= x1; y += 5) years.push(y)
  const ticks = []
  for (let v = lo; v <= hi; v += (hi - lo) / 4) ticks.push(v)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="chart" role="img" aria-label="HDB Resale Price Index, recorded and predicted">
      {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 8} y={Y(v) + 4} className="ax" textAnchor="end">{Math.round(v)}</text></g>)}
      {years.map((y) => <text key={y} x={L + ((y - x0) / (x1 - x0)) * (W - L - R)} y={H - 8} className="ax" textAnchor="middle">{y}</text>)}
      <rect x={X(last[0])} y={T} width={W - R - X(last[0])} height={H - T - B} fill="var(--wash)" />
      <polygon points={band(fc)} fill="var(--iris-soft)" opacity=".7" />
      {fc2 && <polygon points={band(fc2)} fill="var(--alt-soft)" opacity=".6" />}
      <polyline points={hist.map((h) => `${X(h[0])},${Y(h[1])}`).join(' ')} fill="none" stroke="#000" strokeWidth="2" />
      <polyline points={[last, ...fc].map((p) => `${X(p[0])},${Y(p[1])}`).join(' ')} fill="none" stroke="var(--iris)" strokeWidth="2.2" strokeDasharray="6 5" />
      {fc2 && <polyline points={[last, ...fc2].map((p) => `${X(p[0])},${Y(p[1])}`).join(' ')} fill="none" stroke="var(--alt)" strokeWidth="2.2" strokeDasharray="6 5" />}
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="base" />
    </svg>
  )
}
