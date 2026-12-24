import { useState } from 'react'
import { Timeline, FactorBars, LockIcon } from './ui'
import { seriesFor } from '../series'
import { site, listOf, sgd, sgdK, titleCase, flatLabel, storeyLabel } from '../api'
import { factorInfo } from '../factorInfo'

const CheckIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M2.5 7.5l3 3 6-7" /></svg>
)

const yearsLabel = (y) => `${y} ${y === 1 ? 'year' : 'years'}`
const round1k = (v) => Math.round(v / 1000) * 1000

// The five features that move today's estimate most, plus everything else in one line, so the list adds up.
function todayFactors(result) {
  const top = result.factors.slice(0, 5)
  const rest = result.factors.slice(5).reduce((a, f) => a + f.effect_sgd, 0)
  return Math.abs(rest) >= 500 ? [...top, { name: 'All other features', effect_sgd: rest, detail: 'Location within the town, schools, malls and the rest, combined' }] : top
}

// The steps from today's estimate to the prediction, named in plain words.
function futureSteps(h) {
  return h.breakdown.map((b) => {
    if (b.key === 'market') return { ...b, name: `Market growth (${h.market_change_pct >= 0 ? '+' : ''}${h.market_change_pct}% for HDB flats)` }
    if (b.key === 'ageing') return { ...b, name: `Shorter lease (${Math.floor(h.remaining_lease_years)} years left by then)` }
    return b
  })
}

// The user's extra details, as bars, with the limit shown as its own line when it applied.
function detailBars(d) {
  const items = d.items.map((it) => ({
    name: `${it.category}: ${it.unit_label ? `${it.quantity} ${it.unit_label}` : it.option}${it.year_done ? ` (${it.year_done})` : ''}`,
    effect_sgd: it.effect_sgd,
  }))
  const sum = items.reduce((a, x) => a + x.effect_sgd, 0)
  if (d.capped) items.push({ name: `Limit: extra details move the estimate by at most ${d.cap_pct}%`, effect_sgd: d.total_sgd - sum })
  return items
}

export default function ResultView({ result, plan, horizon, setHorizon, onEdit, onNew, onAddDetails, onRepredict, onOutlook, onUpgrade, onSave, onReport, onKeep }) {
  const [working, setWorking] = useState(null) // 'save' or 'report' while its request runs
  const [keeping, setKeeping] = useState(false) // choosing why to keep the flat
  const during = (name, fn) => async () => { setWorking(name); try { await fn() } finally { setWorking(null) } }
  const today = result.estimated_price
  const base = result.future[0]
  const h = base.horizons.find((x) => x.years === horizon) || base.horizons[0]
  const change = h.predicted_price - today
  const u = result.inputs_used
  const ob = result.model.outlook.backtest
  const premium = plan === 'premium'
  // saved on the Free plan before the model was updated, so the Premium parts cannot be added to it
  const needsNew = premium && !!result.access?.premium_needs_new_prediction
  const unlock = needsNew ? onRepredict : onUpgrade
  const lockText = needsNew ? 'Predict again' : 'Premium'
  const up = result.location.upcoming_mrt?.[0]
  const bt = ob[String(h.years)] || ob['5']
  const mapePct = Math.round(result.model.metrics.mape * 1000) / 10
  const det = result.details
  const steps = futureSteps(h)

  return (
    <>
      <section className="hero-sun">
        <div>
          <h1 className="addr">{titleCase(u.address)}{u.postal_code ? `, Singapore ${u.postal_code}` : ''}</h1>
          <p className="spec">{flatLabel(u.flat_type)}, {u.floor_area_sqm} sqm, storey {storeyLabel(u.storey_range)}, {u.flat_model}, {Math.floor(u.remaining_lease_years)} years of lease left</p>
          {needsNew && (
            <p className="repredict">
              You saved this on the Free plan, and the model has been updated since, so the Premium details cannot be added to it.{' '}
              <button className="pill dark" onClick={onRepredict}>Predict it again</button>
            </p>
          )}
          {up && <p className="spec">New MRT nearby: {up.name} ({up.line}) opens {up.opens}, {up.dist_km.toFixed(2)} km away. Included from that date.</p>}

          <div className="now-strip">
            <span>Worth today</span><b>{sgd(today)}</b>
            <span className="now-rng">likely {sgdK(result.lower_bound)} to {sgdK(result.upper_bound)}</span>
          </div>
          {det && <p className="small" style={{ margin: '-6px 0 14px' }}>Includes your {det.items.length} extra {det.items.length === 1 ? 'detail' : 'details'} ({det.total_sgd >= 0 ? '+' : '−'}{sgd(Math.abs(det.total_sgd))}). The model alone: {sgd(det.model_estimate)}.</p>}

          <p className="plab">Predicted price in {yearsLabel(h.years)} ({h.target})</p>
          <p className="serif bigprice" aria-live="polite">{sgd(h.predicted_price)}</p>
          <p className="change" style={{ margin: 0 }}>
            <b>{change >= 0 ? 'Up' : 'Down'} {sgd(Math.abs(change))}</b> ({change >= 0 ? '+' : '−'}{Math.abs((change / today) * 100).toFixed(1)}%) from today
          </p>
          <p className="small" style={{ margin: '4px 0 0' }}>
            Most likely between <b>{sgd(h.lower_bound)}</b> and <b>{sgd(h.upper_bound)}</b> (a 9 in 10 chance). Assumes the economy follows its usual path.
          </p>

          <div className="field" style={{ margin: '22px 0 0' }}>
            <span className="lab" id="hz-lab" style={{ color: '#2b2b28' }}>Show the prediction for</span>
            <div className="seg" role="group" aria-labelledby="hz-lab" style={{ background: 'rgba(255,255,255,.55)' }}>
              {site.horizons.map((y) => {
                const ok = base.horizons.some((x) => x.years === y && x.available)
                return (
                  <button key={y} type="button" aria-pressed={h.years === y} disabled={!ok} onClick={() => setHorizon(y)}
                    title={ok ? undefined : needsNew ? `Predict this flat again to see the ${listOf(site.premium_horizons)}-year predictions` : `The ${listOf(site.premium_horizons)}-year predictions are part of Premium`}>
                    {yearsLabel(y)}{!ok && <> <LockIcon /></>}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="acts">
            <button className="pill primary" onClick={during('save', onSave)} disabled={!!result.saved_at || working === 'save'} aria-describedby="save-help">
              {result.saved_at ? <><CheckIcon /> Saved</> : 'Save prediction'}
            </button>
            {result.property_id
              ? <a className="pill dark" href={`#/properties/${result.property_id}`}>Open in My properties</a>
              : <button className="pill dark" aria-expanded={keeping} onClick={() => setKeeping(!keeping)}>Add to My properties</button>}
            <button className="pill line" onClick={onOutlook}>Compare economic scenarios</button>
            <button className="pill line" onClick={during('report', onReport)} disabled={working === 'report'}>{working === 'report' && <span className="loading" />}Download report (PDF){!premium && <> <span className="lock"><LockIcon /> Premium</span></>}</button>
            <button className="pill line" onClick={onEdit}>Change the details</button>
            <button className="pill line" onClick={onNew}>Predict another flat</button>
          </div>
          {keeping && !result.property_id && (
            <div className="keep-box">
              <span>Is this flat yours?</span>
              <button className="pill sm dark" disabled={working === 'keep'} onClick={during('keep', () => onKeep('own'))}>I own it</button>
              <button className="pill sm dark" disabled={working === 'keep'} onClick={during('keep', () => onKeep('considering'))}>I’m considering it</button>
            </div>
          )}
          <p className="small" id="save-help" style={{ margin: '10px 0 0', color: '#2b2b28' }}>
            {result.saved_at ? 'Saved to your account. Reopen it any time from Saved.' : 'Saving keeps these exact figures in your account.'}
          </p>
        </div>

        <div>
          <div className="key" aria-hidden="true">
            <span><i className="dk" /> Today</span><span><i className="ln" /> Predicted price</span><span><i className="sq" /> Likely range (9 in 10)</span>
          </div>
          <Timeline today={today} series={seriesFor([base])} lockedFrom={!premium || needsNew ? site.premium_horizons[0] : null} onUnlock={unlock} lockLabel={lockText} />
          <div className="hz">
            {site.horizons.map((y) => base.horizons.find((x) => x.years === y) || { years: y, available: false }).map((x) => (x.available ? (
              <button key={x.years} type="button" className={`hz-cell${x.years === h.years ? ' on' : ''}`} onClick={() => setHorizon(x.years)}
                aria-pressed={x.years === h.years} aria-label={`Show the ${yearsLabel(x.years)} prediction, ${sgd(x.predicted_price)}`}>
                <span className="small">In {yearsLabel(x.years)}</span>
                <b>{sgdK(x.predicted_price)}</b>
                <span className="rng">likely {sgdK(x.lower_bound)}–{sgdK(x.upper_bound)}</span>
              </button>
            ) : (
              <div key={x.years} className="hz-cell">
                <span className="small">In {yearsLabel(x.years)}</span>
                <b style={{ color: 'rgba(0,0,0,.3)' }}>S$—</b>
                <button className="lock unlock" onClick={unlock}><LockIcon /> {lockText}</button>
              </div>
            )))}
          </div>
          <p className="small hz-note">The shaded band shows where the price will most likely be. It widens further ahead because the future is less certain.</p>
        </div>
      </section>

      <div className="cols3">
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--sun)', outline: '1.5px solid #000' }} />Why it’s worth {sgdK(today)} today</h2>
          <p className="muted" style={{ marginTop: 0 }}>A typical HDB flat sells for about <b>{sgd(round1k(result.baseline_price))}</b>. These features make this flat worth more or less. Hover over or tap <span className="itip-hint" aria-hidden="true">ⓘ</span> to see what each one means.</p>
          <FactorBars items={todayFactors(result)} round info={factorInfo} />
          {det ? (
            <>
              <div className="sumline"><span>The model’s estimate</span><b>{sgd(det.model_estimate)}</b></div>
              <p className="lab" style={{ margin: '18px 0 8px' }}>Your extra details</p>
              <FactorBars items={detailBars(det)} details={false} round />
              <div className="sumline"><span>This flat today, with your details</span><b>{sgd(today)}</b></div>
              <p className="small" style={{ margin: '6px 0 0' }}>The model learns from sale records, which do not include renovations or fittings. These adjustments are our team’s assumptions, and the accuracy figures on this page were tested without them. <button className="linkbtn" onClick={onAddDetails}>Change extra details</button></p>
            </>
          ) : (
            <>
              <div className="sumline"><span>This flat today</span><b>{sgd(today)}</b></div>
              <p className="small" style={{ margin: '10px 0 0' }}>Renovated, new air-conditioners or a great view? <button className="linkbtn" onClick={onAddDetails}>Add extra details</button> to reflect them.</p>
            </>
          )}
          <p className="small" style={{ margin: '6px 0 0' }}>Most likely between {sgd(result.lower_bound)} and {sgd(result.upper_bound)}, at {result.market_level.label} prices.</p>
        </section>

        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--iris)' }} />How it gets to {sgdK(h.predicted_price)} in {yearsLabel(h.years)}</h2>
          <p className="muted" style={{ marginTop: 0 }}>Starting from today’s <b>{sgd(today)}</b>, {['', 'one thing changes', 'two things change', 'three things change', 'four things change'][steps.length] || `${steps.length} things change`} the price:</p>
          <FactorBars items={steps} details={false} round info={factorInfo} />
          <div className="sumline"><span>Predicted in {yearsLabel(h.years)}</span><b>{sgd(h.predicted_price)}</b></div>
          {h.new_mrt && <p className="small" style={{ margin: '6px 0 0' }}>Includes the gain from {h.new_mrt.name} station opening {h.new_mrt.opens}.</p>}
          {(!premium || needsNew) && (
            <p className="small" style={{ marginTop: 14 }}>
              Premium shows what drives the market growth: GDP, interest rates, inflation, population, supply and cooling measures.{' '}
              <button className="lock" style={{ border: 0, cursor: 'pointer' }} onClick={unlock}><LockIcon /> {needsNew ? 'Predict again' : 'Try Premium'}</button>
            </p>
          )}
        </section>

        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--coral)' }} />How far to trust it</h2>
          <div className="kv">
            <b>Within {mapePct}%</b>
            <span><b className="kv-lab">Today’s estimate</b> is usually this close, about ±{sgdK(today * mapePct / 100)} for this flat. Tested on {result.model.metrics.test_sales.toLocaleString()} recent sales the model had not seen.</span>
          </div>
          <div className="kv">
            <b>Within {bt.mean_abs_error_pct}%</b>
            <span><b className="kv-lab">The {h.years}-year prediction</b> is usually this close, about ±{sgdK(h.predicted_price * bt.mean_abs_error_pct / 100)}. Tested on forecasts made every quarter since 2005. Simple guesses did worse: {bt.average_growth_mean_abs_error_pct}% off assuming average growth, {bt.no_change_mean_abs_error_pct}% assuming no change.</span>
          </div>
          <table className="tbl nowrap" style={{ marginTop: 6 }}>
            <caption className="lab" style={{ textAlign: 'left', fontSize: 13, color: 'var(--ink2)', paddingBottom: 8 }}>Recent sales of the same flat type in this block, at the price paid then</caption>
            <thead><tr><th>Month</th><th>Storey</th><th className="r">Price</th></tr></thead>
            <tbody>
              <tr className="you"><td>Today (estimate)</td><td>{storeyLabel(u.storey_range)}</td><td className="r">{sgd(today)}</td></tr>
              {result.comparables.slice(0, 4).map((c, i) => (
                <tr key={i}><td>{c.month}</td><td>{storeyLabel(c.storey_range)}</td><td className="r">{sgd(c.resale_price)}</td></tr>
              ))}
              {!result.comparables.length && <tr><td colSpan="3" className="muted">No matching sales on record.</td></tr>}
            </tbody>
          </table>
        </section>
      </div>

      <div className="limits">
        <ul className="fine">
          {result.limitations.map((l) => <li key={l}>{l}</li>)}
          {u.warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>
      </div>
    </>
  )
}
