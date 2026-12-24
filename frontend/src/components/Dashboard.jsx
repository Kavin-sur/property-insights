import { useEffect, useState } from 'react'
import { getDashboard, sgd, sgdK, titleCase, flatLabel, townLabel, dateLabel, CHOICE_LABELS } from '../api'
import { LockIcon } from './ui'

// Small price trend for a town card: quarterly medians, last point marked.
function Spark({ history }) {
  const W = 220, H = 56, P = 4
  const v = history.map((h) => h[1])
  const lo = Math.min(...v), hi = Math.max(...v)
  const X = (i) => P + (i / (v.length - 1)) * (W - 2 * P)
  const Y = (x) => P + (1 - (x - lo) / (hi - lo || 1)) * (H - 2 * P)
  const pts = v.map((x, i) => `${X(i)},${Y(x)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={`Median price from ${sgdK(v[0])} in ${history[0][0]} to ${sgdK(v[v.length - 1])} in ${history[history.length - 1][0]}`}>
      <polyline points={pts} fill="none" stroke="var(--ink)" strokeWidth="2" strokeLinejoin="round" />
      <circle cx={X(v.length - 1)} cy={Y(v[v.length - 1])} r="4" fill="var(--blue)" stroke="#fff" strokeWidth="1.5" />
    </svg>
  )
}

const pctText = (p) => `${p >= 0 ? '+' : '−'}${Math.abs(p).toFixed(1)}%`

export default function Dashboard({ user, onAction, onOpenSaved }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { getDashboard().then(setD).catch((e) => setErr(e.message)) }, [user.profile?.updated_at, user.plan])

  if (err) return <div className="fo"><p className="err" role="alert">{err}</p></div>
  if (!d) return <div className="fo"><p><span className="loading" /> Loading your dashboard</p></div>
  if (d.needs_profile) {
    return (
      <div className="fo">
        <div className="gate">
          <p className="serif" style={{ margin: 0 }}>Tell us what you are looking for and your dashboard will follow it.</p>
          <a className="pill dark" href="#/account">Complete your profile</a>
          <a className="pill line" href="#/predict">Predict a flat</a>
          {user.role === 'admin' && <a className="pill line" href="#/admin">Open the admin pages</a>}
        </div>
      </div>
    )
  }
  const a = d.primary_action
  const p = user.profile
  return (
    <div className="fo dash">
      <div className="fo-head">
        <div>
          <p className="crumb">Your dashboard</p>
          <h1 className="serif d2">Hello, {d.greeting}</h1>
          <p className="muted" style={{ margin: '8px 0 0' }}>
            You are {d.intent_text}, following {p.towns.map(townLabel).join(', ')}{p.budget_range !== 'not_sure' && <> with a budget of {CHOICE_LABELS.budget_range[p.budget_range].replace('Under ', 'under ').replace('Over ', 'over ')}</>}.{' '}
            <a href="#/account">Change this</a>
          </p>
        </div>
      </div>

      <div className="dash-top">
        <section className="dash-act field-sun">
          <h2 className="serif">{a.title}</h2>
          <p>{a.text}</p>
          <button className="pill dark lg" onClick={() => onAction(a)}>{a.cta}</button>
          <p className="small" style={{ margin: '14px 0 0' }}>{d.prediction_count === 0 ? 'You have not checked a flat yet.' : `${d.prediction_count} ${d.prediction_count === 1 ? 'flat' : 'flats'} checked so far. ${d.saved_count ? `${d.saved_count} saved ${d.saved_count === 1 ? 'prediction' : 'predictions'}.` : 'Nothing saved yet.'}`}</p>
        </section>
        <section className="dash-market">
          <h2 className="sec"><i className="dot" style={{ background: 'var(--iris)' }} />HDB resale prices, all of Singapore</h2>
          <p className="muted" style={{ marginTop: 0 }}>Predicted change from {d.market.label} under the baseline outlook.</p>
          <div className="dm-row">
            {d.market.horizons.map((h) => <div key={h.years}><span className="small">In {h.years} {h.years === 1 ? 'year' : 'years'}</span><b>{pctText(h.pct)}</b></div>)}
            {d.market.locked.map((y) => <div key={y} className="off"><span className="small">In {y} years</span><a className="lock" href="#/premium"><LockIcon /> Premium</a></div>)}
          </div>
          <a className="h-link" href="#/outlook">Open the future outlook</a>
        </section>
      </div>

      <section className="dash-sec">
        <div className="h-head row"><h2 className="sec"><i className="dot" style={{ background: 'var(--blue)' }} />Towns you follow</h2><a className="h-link" href={user.premium ? '#/compare' : '#/premium'}>{user.premium ? 'Compare towns' : 'Compare towns with Premium'}</a></div>
        <p className="muted" style={{ marginTop: 0 }}>{d.towns_why}</p>
        <div className="town-cards">
          {d.towns.map((t) => (
            <article key={t.town} className="town-card">
              <h3>{townLabel(t.town)}</h3>
              <p className="small muted" style={{ margin: 0 }}>{flatLabel(t.flat_type)}</p>
              {t.median_price_today ? (
                <>
                  <p className="tc-price">{sgd(t.median_price_today)}</p>
                  <p className="small" style={{ margin: 0 }}>median today{t.change_3y_pct != null && <>, <b className={t.change_3y_pct >= 0 ? 'up' : 'dn'}>{pctText(t.change_3y_pct)}</b> in 3 years</>}</p>
                  {t.history?.length > 2 && <Spark history={t.history} />}
                  <p className="fine" style={{ margin: 0 }}>{t.sales} sales, {t.period}</p>
                </>
              ) : <p className="small muted">Too few {flatLabel(t.flat_type)} sales here recently for a reliable median.</p>}
            </article>
          ))}
        </div>
      </section>

      <div className="dash-two">
        {d.budget && (
          <section className="dash-sec">
            <h2 className="sec"><i className="dot" style={{ background: 'var(--mint)', outline: '1.5px solid #000' }} />Towns within your budget</h2>
            <p className="muted" style={{ marginTop: 0 }}>{d.budget.why}</p>
            {d.budget.towns.length === 0 ? <p className="small">No town’s median {flatLabel(d.budget.flat_type)} price is in this range right now. Try another flat type on your account page.</p> : (
              <table className="tbl"><tbody>
                {d.budget.towns.map((t) => <tr key={t.town}><td>{townLabel(t.town)}{t.in_your_towns && <span className="ftag free">You follow it</span>}</td><td className="r">{sgd(t.median_price_today)}</td></tr>)}
              </tbody></table>
            )}
            {d.budget.count > d.budget.towns.length && <p className="fine">{d.budget.count} towns fit in total. Towns you follow come first, then the lowest prices.</p>}
          </section>
        )}

        {d.eligibility.length > 0 && (
          <section className="dash-sec">
            <h2 className="sec"><i className="dot" style={{ background: 'var(--coral)' }} />Buying a resale flat: what applies to you</h2>
            <p className="muted" style={{ marginTop: 0 }}>{d.eligibility_why}</p>
            {d.eligibility.map((n) => (
              <div key={n.title} className="note-card">
                <b>{n.title}</b><p>{n.text}</p>
                <a className="h-link" href={n.link} target="_blank" rel="noreferrer">Read the rules on HDB’s site</a>
                <p className="fine" style={{ margin: '6px 0 0' }}>{n.source}</p>
              </div>
            ))}
          </section>
        )}

        {d.tips.length > 0 && (
          <section className="dash-sec">
            <h2 className="sec"><i className="dot" style={{ background: 'var(--coral)' }} />Before you sell</h2>
            {d.tips.map((n) => <div key={n.title} className="note-card"><b>{n.title}</b><p>{n.text}</p></div>)}
          </section>
        )}

        <section className="dash-sec">
          <div className="h-head row"><h2 className="sec"><i className="dot" style={{ background: 'var(--mint)', outline: '1.5px solid #000' }} />My properties</h2>{d.properties.length > 0 && <a className="h-link" href="#/properties">All {d.properties.length}</a>}</div>
          {d.properties.length === 0 ? <p className="muted">{d.intent === 'selling' ? 'Predict your flat, then add it here to follow its value.' : 'Keep a flat you own or may buy, and check offers against our estimate.'}</p> : (
            <ul className="dash-saved">
              {d.properties.slice(0, 3).map((x) => (
                <li key={x.property_id}>
                  <a className="ds-link" href={`#/properties/${x.property_id}`}>
                    <b>{x.name}</b>
                    <span className="small muted">{x.purpose === 'own' ? 'You own it' : 'Considering'}{x.asking_price ? `, asking ${sgdK(x.asking_price)}` : ''}</span>
                  </a>
                  {x.latest && <span className="r"><b>{sgdK(x.latest.estimated_price)}</b></span>}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="dash-sec">
          <div className="h-head row"><h2 className="sec"><i className="dot" style={{ background: 'var(--blush)' }} />Your saved predictions</h2>{d.saved_count > 0 && <a className="h-link" href="#/saved">All {d.saved_count}</a>}</div>
          {d.saved.length === 0 ? <p className="muted">Predictions you save appear here.</p> : (
            <ul className="dash-saved">
              {d.saved.map((s) => (
                <li key={s.prediction_id}>
                  <button type="button" onClick={() => onOpenSaved(s.prediction_id)}>
                    <b>{s.label || titleCase(s.address)}</b>
                    <span className="small muted">{flatLabel(s.flat_type)}, saved {dateLabel(s.saved_at)}</span>
                  </button>
                  <span className="r"><b>{sgdK(s.estimated_price)}</b>{s.details_count > 0 && <span className="fine" style={{ display: 'block' }}>with {s.details_count} extra {s.details_count === 1 ? 'detail' : 'details'}</span>}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {d.upsell && (
          <section className="dash-sec dash-up field-coral">
            <h2 className="sec">What Premium adds</h2>
            <ul className="ticks">{d.upsell.map((u) => <li key={u}>{u}</li>)}</ul>
            <a className="pill dark" href="#/premium">See Premium</a>
          </section>
        )}
      </div>
    </div>
  )
}
