import { useEffect, useState } from 'react'
import { site, listOf, subscribe, cancelSubscription, resumeSubscription, getPayments, dateLabel } from '../api'
import { allFeatures } from '../features'

// From the shared feature list, so this page matches the features page and the server.
const freeList = () => ['Today’s price with its range and reasons', 'Extra property details', `${listOf(site.free_horizons)}-year predictions (baseline)`, 'Your dashboard, saved predictions and the national outlook']
const premiumList = () => ['Everything in Free', ...allFeatures().filter((f) => f.plan !== 'free').map((f) => (f.plan === 'partial' ? `${f.name}: ${f.premium.toLowerCase()}` : f.name))]
// Test mode only: how the simulated payment turns out, so a failed payment can be tried too
const SCENARIOS = [['succeed', 'Goes through'], ['decline', 'Is declined'], ['error', 'Gets no answer from the payment service']]
const FAILED = { decline: 'Declined', error: 'No answer' }

function Payments({ version }) {
  const [rows, setRows] = useState([])
  useEffect(() => { getPayments().then(setRows).catch(() => {}) }, [version])
  if (!rows.length) return null
  return (
    <table className="tbl" style={{ marginTop: 26 }}>
      <caption className="lab" style={{ textAlign: 'left', fontSize: 13, color: 'var(--ink2)', paddingBottom: 8 }}>Payment history (test mode)</caption>
      <thead><tr><th>Date</th><th>For</th><th className="r">Result</th></tr></thead>
      <tbody>{rows.map((p, i) => (
        <tr key={i}><td>{dateLabel(p.created_at)}</td><td>Premium, 1 month</td><td className="r">{p.outcome === 'succeeded' ? `Paid S$${p.amount_sgd.toFixed(2)}` : `${FAILED[p.scenario]}, not charged`}</td></tr>
      ))}</tbody>
    </table>
  )
}

function Subscribe({ price, onChanged, onTried }) {
  const [scenario, setScenario] = useState('succeed')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [renews] = useState(() => new Date(Date.now() + site.premium_period_days * 86400000).toISOString())
  const pay = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { onChanged((await subscribe(scenario)).user) } catch (ex) { setErr(ex.message) } finally { setBusy(false); onTried() }
  }
  return (
    <form onSubmit={pay}>
      <h2 className="sec">Your order</h2>
      <dl className="order">
        <div><dt>Premium, monthly</dt><dd>{price}</dd></div>
        <div><dt>Renews</dt><dd>{dateLabel(renews)}, then every {site.premium_period_days} days</dd></div>
        <div className="total"><dt>Due today</dt><dd>{price}</dd></div>
      </dl>
      <div className="testmode">
        <b>Test mode.</b> Payments are simulated: no card is needed and nothing is charged.
        <details>
          <summary>Try a payment that fails</summary>
          <fieldset className="radios">
            <legend className="lab">The payment</legend>
            {SCENARIOS.map(([v, label]) => (
              <label key={v}><input type="radio" name="scenario" value={v} checked={scenario === v} onChange={() => setScenario(v)} /> {label}</label>
            ))}
          </fieldset>
        </details>
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      <button className="pill primary lg" disabled={busy}>{busy && <span className="loading" />}Start Premium</button>
      <p className="small" style={{ margin: '12px 0 0' }}>By starting you agree to the <a href="#/terms">terms</a>. Cancel any time on this page.</p>
    </form>
  )
}

function Manage({ user, onChanged }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const act = (fn) => async () => {
    setBusy(true); setErr(null)
    try { onChanged((await fn()).user); setConfirm(false) } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <>
      <h2 className="sec">Your subscription</h2>
      {user.plan_ends_at ? (
        <p>Premium is cancelled and ends on <b>{dateLabel(user.plan_ends_at)}</b>. You keep every Premium feature until then.</p>
      ) : (
        <p>Premium is active. It renews on <b>{dateLabel(user.plan_renews_at)}</b>.</p>
      )}
      <p className="muted">Predictions you saved on the Free plan gain the {listOf(site.premium_horizons)}-year prices and the economic factors the next time you open them. Their saved figures stay the same.</p>
      {err && <p className="err" role="alert">{err}</p>}
      {user.plan_ends_at ? (
        <>
          <button className="pill primary" disabled={busy} onClick={act(resumeSubscription)}>{busy && <span className="loading" />}Resume Premium</button>
          <p className="small" style={{ margin: '12px 0 0' }}>Nothing to pay now. Your plan would renew on {dateLabel(user.plan_ends_at)}.</p>
        </>
      ) : confirm ? (
        <div className="confirm" role="group" aria-label="Confirm cancellation" style={{ justifyContent: 'flex-start' }}>
          <span>Stop renewing? Premium stays on until {dateLabel(user.plan_renews_at)}, then your account returns to the Free plan. Saved predictions are kept.</span>
          <button className="pill sm line" onClick={() => setConfirm(false)}>Keep Premium</button>
          <button className="pill sm danger" disabled={busy} onClick={act(cancelSubscription)}>Cancel subscription</button>
        </div>
      ) : (
        <button className="pill line" onClick={() => setConfirm(true)}>Cancel subscription</button>
      )}
    </>
  )
}

export default function PremiumPage({ user, meta, onChanged }) {
  const [tries, setTries] = useState(0)
  const price = `S$${meta.premium_price_sgd.toFixed(2)}`
  const tried = () => setTries((n) => n + 1)
  return (
    <div className="fo">
      <div className="fo-head">
        <div>
          <p className="crumb">Plans</p>
          <h1 className="serif d2">{user.plan === 'premium' ? 'Your Premium plan' : 'Look further ahead with Premium'}</h1>
        </div>
      </div>
      <div className="plans">
        <section className="plan-card">
          <h2 className="serif">Registered</h2>
          <p className="price">S$0<span> free</span></p>
          <ul className="ticks">{freeList().map((f) => <li key={f}>{f}</li>)}</ul>
        </section>
        <section className="plan-card field-coral">
          <h2 className="serif">Premium</h2>
          <p className="price">{price}<span> a month</span></p>
          <ul className="ticks">{premiumList().map((f) => <li key={f}>{f}</li>)}</ul>
          <p className="small" style={{ margin: 0 }}>Cancel any time. Premium continues to the end of the month you paid for.</p>
        </section>
        <section className="paybox">
          {user.role === 'admin' && user.plan !== 'premium' ? (
            <><h2 className="sec">Admin account</h2><p>Admins can use every Premium feature without a subscription.</p></>
          ) : user.plan === 'premium' ? (
            <Manage user={user} onChanged={onChanged} />
          ) : (
            <Subscribe price={price} onChanged={onChanged} onTried={tried} />
          )}
          <Payments version={`${tries}-${user.plan}-${user.plan_ends_at}`} />
        </section>
      </div>
    </div>
  )
}
