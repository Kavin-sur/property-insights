import { Timeline, FactorBars, LockIcon } from './ui'
import { seriesFor } from '../series'
import { sgd, sgdK, titleCase, flatLabel, storeyLabel } from '../api'

const CheckIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M2.5 7.5l3 3 6-7" /></svg>
)

export default function ResultView({ result, plan, user, horizon, setHorizon, onEdit, onOutlook, onUpgrade, onSave, onReport }) {
  const today = result.estimated_price
  const base = result.future[0]
  const h = base.horizons.find((x) => x.years === horizon) || base.horizons[0]
  const change = h.predicted_price - today
  const u = result.inputs_used
  const ob = result.model.outlook.backtest
  const premium = plan === 'premium'
  const up = result.location.upcoming_mrt?.[0]
  const bt = ob[String(h.years)] || ob['5']

  return (
    <>
      <section className="hero-sun">
        <div>
          <h1 className="addr">{titleCase(u.address)}{u.postal_code ? `, Singapore ${u.postal_code}` : ''}</h1>
          <p className="spec">{flatLabel(u.flat_type)}, {u.floor_area_sqm} sqm, storey {storeyLabel(u.storey_range)}, {u.flat_model}, {Math.floor(u.remaining_lease_years)} years of lease left</p>
          {up && <p className="spec">New MRT nearby: {up.name} ({up.line}) opens {up.opens}, {up.dist_km.toFixed(2)} km away. Included from that date.</p>}

          <p className="plab">Predicted price in {h.years} {h.years === 1 ? 'year' : 'years'} ({h.target}), baseline outlook</p>
          <p className="serif bigprice" aria-live="polite">{sgd(h.predicted_price)}</p>
          <p className="change" style={{ margin: 0 }}>
            <b>{change >= 0 ? '+' : '−'}{sgd(Math.abs(change))}</b> ({change >= 0 ? '+' : '−'}{Math.abs((change / today) * 100).toFixed(1)}%) compared with today’s {sgd(today)}
          </p>
          <p className="small" style={{ margin: '4px 0 0' }}>90% range {sgd(h.lower_bound)} to {sgd(h.upper_bound)}</p>

          <div className="field" style={{ margin: '22px 0 0' }}>
            <span className="lab" id="hz-lab" style={{ color: '#2b2b28' }}>Show the prediction for</span>
            <div className="seg" role="group" aria-labelledby="hz-lab" style={{ background: 'rgba(255,255,255,.55)' }}>
              {[1, 3, 5, 10].map((y) => {
                const ok = base.horizons.some((x) => x.years === y && x.available)
                return (
                  <button key={y} type="button" aria-pressed={h.years === y} disabled={!ok} onClick={() => setHorizon(y)}
                    title={ok ? undefined : 'The 10-year prediction is part of Premium'}>
                    {y} {y === 1 ? 'year' : 'years'}{!ok && <> <LockIcon /></>}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="acts">
            <button className="pill primary" onClick={onSave} disabled={!!result.saved_at} aria-describedby="save-help">
              {result.saved_at ? <><CheckIcon /> Saved</> : 'Save prediction'}
            </button>
            <button className="pill dark" onClick={onOutlook}>Compare economic scenarios</button>
            <button className="pill line" onClick={onReport}>Download report (PDF){!premium && <> <span className="lock"><LockIcon /> Premium</span></>}</button>
            <button className="pill line" onClick={onEdit}>Change the details</button>
          </div>
          <p className="small" id="save-help" style={{ margin: '10px 0 0', color: '#2b2b28' }}>
            {result.saved_at ? 'Saved to your account. Reopen it any time from Saved.' : user ? 'Saving keeps these exact figures in your account.' : 'Log in or create a free account to save this prediction.'}
          </p>
        </div>

        <div>
          <div className="key" aria-hidden="true">
            <span><i className="dk" /> Today</span><span><i className="ln" /> Baseline prediction</span><span><i className="sq" /> 90% range</span>
          </div>
          <Timeline today={today} series={seriesFor([base])} lockedTen={!premium} onUnlock={onUpgrade} />
          <div className="hz">
            {[1, 3, 5, 10].map((y) => base.horizons.find((x) => x.years === y) || { years: y, available: false }).map((x) => (
              <div key={x.years}>
                <span className="small">{x.years} {x.years === 1 ? 'year' : 'years'}</span>
                {x.available ? (
                  <>
                    <b>{sgdK(x.predicted_price)}</b>
                    <span className="rng">{sgdK(x.lower_bound)}–{sgdK(x.upper_bound)}</span>
                  </>
                ) : (
                  <><b style={{ color: 'rgba(0,0,0,.3)' }}>S$—</b><button className="lock unlock" onClick={onUpgrade}><LockIcon /> Premium</button></>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="cols3">
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--iris)' }} />What changes it by year {h.years}</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            From today, the price moves with the market under the baseline outlook ({h.market_change_pct >= 0 ? '+' : ''}{h.market_change_pct}%) and the shorter lease ({Math.floor(h.remaining_lease_years)} years left by then){h.new_mrt ? <>, and gains from {h.new_mrt.name} station opening {h.new_mrt.opens}</> : null}.
          </p>
          <FactorBars items={h.breakdown} details={false} />
          {!premium && (
            <p className="small" style={{ marginTop: 14 }}>
              Premium splits the market change into GDP, interest rates, inflation, population, supply and cooling measures.{' '}
              <button className="lock" style={{ border: 0, cursor: 'pointer' }} onClick={onUpgrade}><LockIcon /> Try Premium</button>
            </p>
          )}
        </section>

        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--sun)', outline: '1.5px solid #000' }} />What sets today’s price</h2>
          <div className="kv"><b>{sgd(today)}</b><span>Today’s estimate at the {result.market_level.label} market level. 90% range {sgd(result.lower_bound)} to {sgd(result.upper_bound)}.</span></div>
          <p className="muted" style={{ marginTop: 0 }}>Starting from the average flat ({sgdK(result.baseline_price)}), these features move the estimate most:</p>
          <FactorBars items={result.factors.slice(0, 6)} />
        </section>

        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--coral)' }} />How reliable this is</h2>
          <div className="kv"><b>±{Math.round(result.model.metrics.mape * 1000) / 10}%</b><span>typical error of today’s estimate on {result.model.metrics.test_sales.toLocaleString()} recent sales it had not seen</span></div>
          <div className="kv"><b>±{bt.mean_abs_error_pct}%</b><span>typical error of the market outlook over {h.years} {h.years === 1 ? 'year' : 'years'}, tested on forecasts made each quarter since 2005 without knowing the future economy. Assuming prices keep growing at their long-run average was off by {bt.average_growth_mean_abs_error_pct}%; assuming no change, {bt.no_change_mean_abs_error_pct}%.</span></div>
          <table className="tbl" style={{ marginTop: 6 }}>
            <caption className="lab" style={{ textAlign: 'left', fontSize: 13, color: 'var(--ink2)', paddingBottom: 8 }}>Recent sales in this block</caption>
            <thead><tr><th>Month</th><th>Storey</th><th className="r">Price</th></tr></thead>
            <tbody>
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
