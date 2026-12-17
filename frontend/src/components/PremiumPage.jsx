import { useEffect, useState } from 'react'
import { subscribe, cancelSubscription, getPayments, dateLabel } from '../api'

const FREE = ['Today’s price with a 90% range and its reasons', '1 and 3-year predictions (baseline)', 'Save predictions with a free account']
const PREMIUM = ['Everything in Free', 'The 5 and 10-year predictions', 'Every economic scenario and the full factor breakdown', 'Compare towns and saved predictions', 'PDF summary report']
const SCENARIOS = [['succeed', 'Payment succeeds'], ['decline', 'Payment is declined'], ['error', 'Payment service does not respond']]
const OUTCOME = { succeeded: 'Paid', failed: 'Failed' }

function Payments({ version }) {
  const [rows, setRows] = useState([])
  useEffect(() => { getPayments().then(setRows).catch(() => {}) }, [version])
  if (!rows.length) return null
  return (
    <table className="tbl" style={{ marginTop: 22 }}>
      <caption className="lab" style={{ textAlign: 'left', fontSize: 13, color: 'var(--ink2)', paddingBottom: 8 }}>Recent demonstration payments</caption>
      <thead><tr><th>Date</th><th>Demo choice</th><th className="r">Result</th></tr></thead>
      <tbody>{rows.map((p, i) => (
        <tr key={i}><td>{dateLabel(p.created_at)}</td><td>{SCENARIOS.find((s) => s[0] === p.scenario)?.[1]}</td><td className="r">{OUTCOME[p.outcome]}, S${p.amount_sgd.toFixed(2)}</td></tr>
      ))}</tbody>
    </table>
  )
}

function Subscribe({ resume, onChanged, onTried }) {
  const [scenario, setScenario] = useState('succeed')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const pay = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { onChanged((await subscribe(scenario)).user) } catch (ex) { setErr(ex.message) } finally { setBusy(false); onTried() }
  }
  return (
    <form onSubmit={pay} style={{ marginTop: resume ? 22 : 0 }}>
      {!resume && <h2 className="sec">Subscribe to Premium</h2>}
      <p className="muted" style={{ marginTop: 0 }}>This is a demonstration payment. No card details are asked for and nothing is charged.</p>
      <fieldset className="radios">
        <legend className="lab">Demonstration outcome</legend>
        {SCENARIOS.map(([v, label]) => (
          <label key={v}><input type="radio" name="scenario" value={v} checked={scenario === v} onChange={() => setScenario(v)} /> {label}</label>
        ))}
      </fieldset>
      {err && <p className="err" role="alert">{err}</p>}
      <button className="pill primary lg" disabled={busy}>{busy && <span className="loading" />}{resume ? 'Resume Premium' : 'Confirm demo payment'}</button>
    </form>
  )
}

function Manage({ user, onChanged, onTried }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const cancel = async () => {
    setBusy(true); setErr(null)
    try { onChanged((await cancelSubscription()).user); setConfirm(false) } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <>
      <h2 className="sec">Your subscription</h2>
      {user.plan_ends_at ? (
        <p>Premium is cancelled and ends on <b>{dateLabel(user.plan_ends_at)}</b>. You keep every Premium feature until then.</p>
      ) : (
        <p>Premium is active. It renews on <b>{dateLabel(user.plan_renews_at)}</b>.</p>
      )}
      <p className="muted">Predictions you saved on the Free plan gain the 5 and 10-year prices and the economic factors the next time you open them. Their saved figures stay the same.</p>
      {err && <p className="err" role="alert">{err}</p>}
      {!user.plan_ends_at && (confirm ? (
        <div className="confirm" role="group" aria-label="Confirm cancellation" style={{ justifyContent: 'flex-start' }}>
          <span>Cancel renewal? Premium stays on until {dateLabel(user.plan_renews_at)}.</span>
          <button className="pill sm line" onClick={() => setConfirm(false)}>Keep Premium</button>
          <button className="pill sm danger" disabled={busy} onClick={cancel}>Cancel subscription</button>
        </div>
      ) : (
        <button className="pill line" onClick={() => setConfirm(true)}>Cancel subscription</button>
      ))}
      {user.plan_ends_at && <Subscribe resume onChanged={onChanged} onTried={onTried} />}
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
          <h1 className="serif d2">Look further ahead with Premium</h1>
        </div>
      </div>
      <div className="plans">
        <section className="plan-card">
          <h2 className="serif">Free</h2>
          <p className="price">S$0</p>
          <ul className="ticks">{FREE.map((f) => <li key={f}>{f}</li>)}</ul>
        </section>
        <section className="plan-card field-coral">
          <h2 className="serif">Premium</h2>
          <p className="price">{price}<span> a month</span></p>
          <ul className="ticks">{PREMIUM.map((f) => <li key={f}>{f}</li>)}</ul>
          <p className="small" style={{ margin: 0 }}>Cancel any time. Premium continues to the end of the month you paid for.</p>
        </section>
        <section className="paybox">
          {!user ? (
            <>
              <h2 className="sec">Log in first</h2>
              <p className="muted" style={{ marginTop: 0 }}>Premium belongs to an account, so log in or create a free account, then come back here.</p>
              <div className="acts"><a className="pill dark" href="#/account">Log in</a><a className="pill line" href="#/account/new">Create account</a></div>
            </>
          ) : user.role === 'admin' && user.plan !== 'premium' ? (
            <><h2 className="sec">Admin account</h2><p>Admins can use every Premium feature without a subscription.</p></>
          ) : user.plan === 'premium' ? (
            <Manage user={user} onChanged={onChanged} onTried={tried} />
          ) : (
            <Subscribe onChanged={onChanged} onTried={tried} />
          )}
          {user && <Payments version={`${tries}-${user.plan}-${user.plan_ends_at}`} />}
        </section>
      </div>
    </div>
  )
}
