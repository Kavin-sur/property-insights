import { useEffect, useState } from 'react'
import { Timeline, FactorBars, IndexChart, LockIcon } from './ui'
import { factorInfo } from '../factorInfo'
import { seriesFor } from '../series'
import { site, listOf, getOutlook, getScenarios, sgd, titleCase, flatLabel } from '../api'

const yrs = (n) => `${n} ${n === 1 ? 'year' : 'years'}`

export default function OutlookPage({ result, plan, horizon, setHorizon, scenario, setScenario, busy, onStart, onUpgrade }) {
  const [scenarios, setScenarios] = useState([])
  const [idx, setIdx] = useState({})
  const premium = plan === 'premium'

  useEffect(() => { getScenarios().then(setScenarios).catch(() => {}) }, [plan])
  useEffect(() => {
    const want = ['baseline', ...(scenario !== 'baseline' ? [scenario] : [])]
    want.forEach((c) => { if (!idx[c]) getOutlook(c).then((d) => setIdx((s) => ({ ...s, [c]: d }))).catch(() => {}) })
  }, [scenario, plan]) // eslint-disable-line react-hooks/exhaustive-deps

  const sel = scenarios.find((s) => s.code === scenario)
  const base = result?.future[0]
  const alt = result?.future.find((f) => f.scenario === scenario && scenario !== 'baseline')
  const hb = base?.horizons.find((x) => x.years === horizon && x.available) || base?.horizons.find((x) => x.available)
  const ha = alt?.horizons.find((x) => x.years === hb?.years)

  return (
    <div className="fo">
      <div className="fo-head">
        <div>
          <p className="crumb">{result ? `${titleCase(result.inputs_used.address)}, ${flatLabel(result.inputs_used.flat_type)}` : 'Singapore HDB resale market'}</p>
          <h1 className="serif d2">How the economy could move the price</h1>
        </div>
        {result && (
          <div className="seg" role="group" aria-label="Prediction horizon">
            {site.horizons.map((y) => {
              const ok = base.horizons.some((x) => x.years === y && x.available)
              return <button key={y} aria-pressed={hb.years === y} disabled={!ok} onClick={() => setHorizon(y)}>{yrs(y)}{!ok && <> <LockIcon /></>}</button>
            })}
          </div>
        )}
      </div>

      <div className="scn" role="group" aria-label="Economic scenario">
        <span className="lab">Compare with</span>
        <button className="base" aria-disabled="true" tabIndex={-1}>Baseline</button>
        {scenarios.filter((s) => !s.is_baseline).map((s) => (
          <button key={s.code} aria-pressed={scenario === s.code} disabled={s.locked || busy}
            title={s.locked ? 'Scenarios are part of Premium' : s.description}
            onClick={() => setScenario(scenario === s.code ? 'baseline' : s.code)}>
            {s.name}{s.locked && <LockIcon />}
          </button>
        ))}
        {busy && <span className="loading" style={{ marginLeft: 6 }} />}
      </div>

      {!premium && (
        <div className="gate" style={{ marginTop: 18 }}>
          <p className="serif" style={{ margin: 0 }}>Scenarios, the {listOf(site.premium_horizons)}-year predictions and the full factor split are part of Premium.</p>
          <button className="pill dark" onClick={onUpgrade}>See Premium</button>
        </div>
      )}

      {result ? (
        <>
          <div className="fo-grid">
            <div>
              <div className="key" aria-hidden="true" style={{ marginTop: 6 }}>
                <span><i className="dk" /> Today</span><span><i className="ln" /> Baseline</span>
                {alt && <span><i className="ln alt" /> {alt.scenario_name}</span>}
              </div>
              <Timeline today={result.estimated_price} series={seriesFor(alt ? [base, alt] : [base])} width={880} height={380} lockedFrom={premium ? null : 5} onUnlock={onUpgrade} />
            </div>
            <aside className="fo-side">
              <p className="small" style={{ margin: '0 0 4px' }}>In {yrs(hb.years)} ({hb.target})</p>
              <div className="kv2">
                <span><i style={{ background: 'var(--iris)' }} /> Baseline</span>
                <b>{sgd(hb.predicted_price)}</b><em>90% range {sgd(hb.lower_bound)} to {sgd(hb.upper_bound)}</em>
              </div>
              {ha && (
                <div className="kv2">
                  <span><i style={{ background: 'var(--alt)' }} /> {alt.scenario_name}</span>
                  <b>{sgd(ha.predicted_price)}</b>
                  <em>{ha.predicted_price - hb.predicted_price >= 0 ? '+' : '−'}{sgd(Math.abs(ha.predicted_price - hb.predicted_price))} against the baseline</em>
                </div>
              )}
              <p className="asm"><b style={{ fontWeight: 500 }}>{sel?.name || 'Baseline'}:</b> {sel?.description || base.description}</p>
              <p className="fine" style={{ color: '#2b2b28' }}>Scenario values are our own illustrative assumptions, not official forecasts.</p>
            </aside>
          </div>

          <div className="fo-bd">
            <h2 className="sec">What moves the price by year {hb.years}</h2>
            <div className="bd2">
              <div>
                <p className="muted" style={{ marginTop: 0 }}>Baseline. Each bar is the change if that driver followed this path instead of staying neutral.</p>
                <FactorBars items={hb.breakdown} details={false} info={factorInfo} />
              </div>
              <div>
                {ha ? (
                  <>
                    <p className="muted" style={{ marginTop: 0 }}>{alt.scenario_name}.</p>
                    <FactorBars items={ha.breakdown} details={false} info={factorInfo} max={Math.max(...[...hb.breakdown, ...ha.breakdown].map((f) => Math.abs(f.effect_sgd)))} />
                  </>
                ) : (
                  <p className="muted" style={{ marginTop: 0 }}>{premium ? 'Pick a scenario above to see its drivers next to the baseline.' : 'The free plan shows market growth and lease ageing. Premium splits the market part by driver.'}</p>
                )}
              </div>
            </div>
          </div>
        </>
      ) : (
        <div className="gate" style={{ marginTop: 18, background: 'var(--sun)' }}>
          <p className="serif" style={{ margin: 0 }}>Predict a flat first to see how each scenario moves its price.</p>
          <button className="pill primary" onClick={onStart}>Predict a flat</button>
        </div>
      )}

      <div className="fo-bd">
        <h2 className="sec">HDB Resale Price Index, recorded and predicted</h2>
        <p className="muted" style={{ marginTop: 0 }}>The market part of every prediction comes from this national index. Black is recorded (1Q2009 = 100), dashed is predicted, shading is the 90% range.</p>
        <IndexChart data={idx.baseline} alt={scenario !== 'baseline' ? idx[scenario] : null} />
      </div>
    </div>
  )
}
