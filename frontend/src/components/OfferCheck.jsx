import { useState } from 'react'
import { updateProperty, sgd, sgdK } from '../api'

const VERDICTS = {
  below_range: ['Well below our range', 'mint', 'Ask why the price is low. The flat may need work, or have a problem the sale records do not show.'],
  below: ['Below our estimate', 'mint', 'The price is lower than flats like this usually sell for.'],
  close: ['Close to our estimate', 'sun', 'The asking price is in line with what flats like this usually sell for.'],
  above: ['Above our estimate', 'coral', 'There is room to negotiate, unless the flat has something the estimate does not include.'],
  above_range: ['Above our whole range', 'coral', 'Few flats like this sell at this price. Compare it with recent sales in the block before you offer.'],
}
const CASES = { asking: 'the asking price', estimate: 'our estimate', low: 'the low end of our range' }
const yearsLabel = (y) => `${y} ${y === 1 ? 'year' : 'years'}`

// Where the asking price sits on the 90% range, with the usual selling range shaded.
function RangeBar({ o }) {
  const lo = Math.min(o.lower_bound, o.asking_price), hi = Math.max(o.upper_bound, o.asking_price)
  const pad = (hi - lo) * 0.14
  const X = (v) => ((v - lo + pad) / (hi - lo + 2 * pad)) * 100
  return (
    <div className="ob" role="img" aria-label={`Asking price ${sgd(o.asking_price)}. Our estimate is ${sgd(o.estimate)}, most likely between ${sgd(o.lower_bound)} and ${sgd(o.upper_bound)}.`}>
      <div className="ob-ask" style={{ left: `${X(o.asking_price)}%` }}><span>Asking {sgdK(o.asking_price)}</span></div>
      <div className="ob-track">
        <i className="ob-range" style={{ left: `${X(o.lower_bound)}%`, width: `${X(o.upper_bound) - X(o.lower_bound)}%` }} />
        <i className="ob-usual" style={{ left: `${X(o.usual_low)}%`, width: `${X(o.usual_high) - X(o.usual_low)}%` }} />
        <i className="ob-est" style={{ left: `${X(o.estimate)}%` }} />
      </div>
      <div className="ob-ends"><span className="lo" style={{ left: `${X(o.lower_bound)}%` }}>{sgdK(o.lower_bound)}</span><span style={{ left: `${X(o.estimate)}%` }}>Estimate {sgdK(o.estimate)}</span><span className="hi" style={{ left: `${X(o.upper_bound)}%` }}>{sgdK(o.upper_bound)}</span></div>
    </div>
  )
}

export default function OfferCheck({ page, onChanged }) {
  const [text, setText] = useState(page.asking_price ? String(Math.round(page.asking_price)) : '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const o = page.offer
  const value = Number(text)
  const submit = async (e) => {
    e.preventDefault()
    if (!(value >= 50000 && value <= 5000000)) { setErr('Enter a price from S$50,000 to S$5,000,000.'); return }
    setBusy(true); setErr(null)
    try { onChanged(await updateProperty(page.property_id, { asking_price: value })) } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  const v = o && VERDICTS[o.verdict]
  const be = o?.break_even
  return (
    <section className="acc-sec offer" aria-labelledby="offer-title">
      <h2 className="sec" id="offer-title"><i className="dot" style={{ background: 'var(--coral)' }} />Offer check</h2>
      <form className="offer-form" onSubmit={submit} noValidate>
        <div className="field" style={{ margin: 0 }}>
          <label htmlFor="ask">Asking price (S$)</label>
          <input id="ask" className="inp" inputMode="numeric" value={text ? Number(text).toLocaleString('en-SG') : ''} placeholder="650,000"
            onChange={(e) => setText(e.target.value.replace(/\D/g, '').slice(0, 8))} aria-invalid={!!err || undefined} />
        </div>
        <button className="pill dark" disabled={busy || !text}>{busy && <span className="loading" />}Check the price</button>
      </form>
      {err && <p className="err" role="alert">{err}</p>}
      {o && (
        <>
          <div className={`offer-verdict field-${v[1]}`} role="status">
            <p className="serif">{v[0]}</p>
            <p>{o.difference === 0 ? 'The same as our estimate.' : <><b>{sgd(Math.abs(o.difference))}</b> ({Math.abs(o.difference_pct)}%) {o.difference > 0 ? 'more' : 'less'} than our estimate.</>} {v[2]}</p>
            {o.budget && <p>{o.budget.fit === 'within' ? `Within your budget of ${o.budget.label}.` : o.budget.fit === 'over' ? `Over your budget (${o.budget.label}).` : `Under your budget (${o.budget.label}).`}</p>}
          </div>
          <RangeBar o={o} />
          <div className="offer-two">
            <div>
              <h3>What a flat like this usually sells for</h3>
              <p className="offer-num">{sgd(o.usual_low)} to {sgd(o.usual_high)}</p>
              <p className="muted">Our estimate, give or take its usual error of {o.typical_error_pct}%. A sensible range to negotiate in.</p>
            </div>
            <div>
              <h3>When its value could cover what you pay</h3>
              <p className="offer-num">{be.first_year ? `By year ${be.first_year}` : be.years.length ? `Not within ${yearsLabel(be.years.at(-1).years)}` : 'Not known'}</p>
              <p className="muted">
                With stamp duty you pay {sgd(be.price)}.{' '}
                {be.years.map((y) => `In ${yearsLabel(y.years)} we predict ${sgd(y.predicted_price)}`).join('. ')}.
              </p>
            </div>
          </div>
          <h3>Money you need before the loan</h3>
          <p className="muted" style={{ marginTop: 0 }}>HDB values the flat after you have an Option to Purchase. If its value is below your price, you pay the gap in cash.</p>
          <div className="tbl-scroll"><table className="tbl offer-tbl">
            <thead><tr><th>If HDB values it at</th><th className="r">Down payment</th><th className="r">Cash gap</th><th className="r">Stamp duty</th><th className="r">Total</th></tr></thead>
            <tbody>{o.cash.map((c) => (
              <tr key={c.case}><td>{sgd(c.value)}<span className="fine" style={{ display: 'block' }}>{CASES[c.case]}</span></td><td className="r">{sgd(c.down_payment)}</td><td className="r">{sgd(c.cash_gap)}</td><td className="r">{sgd(c.stamp_duty)}</td><td className="r"><b>{sgd(c.total)}</b></td></tr>
            ))}</tbody>
          </table></div>
          <p className="fine">
            A guide, not HDB’s valuation or financial advice. Assumes the largest loan, <a href={o.sources.loan} target="_blank" rel="noreferrer">{o.loan_limit_pct}% of the price or value</a>; yours may be smaller.
            CPF can pay for the down payment (a bank loan needs part of it in cash) but not the cash gap. Uses <a href={o.sources.stamp_duty} target="_blank" rel="noreferrer">Buyer’s Stamp Duty</a> only: extra duty can apply if you own another home or are not a citizen. Legal fees and grants are not included.
          </p>
        </>
      )}
    </section>
  )
}
