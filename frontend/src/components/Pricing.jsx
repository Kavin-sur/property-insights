import { featureGroups } from '../features'

// Included: a solid green tick. Not included: a grey cross. A feature that differs by plan says how instead.
const Mark = ({ on, label }) => (label
  ? <span className="pr-val">{label}</span>
  : (
    <span className={`pr-mark ${on ? 'yes' : 'no'}`} role="img" aria-label={on ? 'Included' : 'Not included'}>
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={on ? 2.6 : 2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={on ? 'M3.2 8.6l3.1 3.1 6.5-7' : 'M4.5 4.5l7 7M11.5 4.5l-7 7'} />
      </svg>
    </span>
  ))

// Registered (Free) against Premium, row by row from the shared feature list.
export default function Pricing({ meta, user, compact = false }) {
  const price = `S$${meta.premium_price_sgd.toFixed(2)}`
  const premiumCta = !user ? <a className="pill dark" href="#/signup">Start free, upgrade any time</a>
    : user.premium ? <a className="pill dark" href="#/premium">Manage your plan</a> : <a className="pill dark" href="#/premium">Upgrade to Premium</a>
  return (
    <div className="pricing">
      <div className="pr-cards">
        <section className="pr-card">
          <h3>Registered</h3>
          <p className="pr-price">S$0<span> free for good</span></p>
          <p>Everything you need to value a flat today and up to {Math.max(...meta.free_horizons)} years ahead, with a dashboard that follows your plans.</p>
          {!user && <a className="pill primary" href="#/signup">Create a free account</a>}
        </section>
        <section className="pr-card field-coral">
          <h3>Premium</h3>
          <p className="pr-price">{price}<span> a month</span></p>
          <p>The {Math.max(...meta.horizons)}-year view, every economic scenario, side-by-side comparisons and PDF reports. Cancel any time.</p>
          {premiumCta}
        </section>
      </div>
      {!compact && (
        <div className="pr-wrap">
          <table className="pr-table">
            <caption className="sr">Features in each plan</caption>
            <thead><tr><th scope="col">Compare plans</th><th scope="col" className="c">Registered<span>Free</span></th><th scope="col" className="c p">Premium<span>{price} a month</span></th></tr></thead>
            {featureGroups().map((g) => (
              <tbody key={g.id}>
                <tr className="pr-group"><th colSpan="2" scope="colgroup">{g.title}</th><td className="p" /></tr>
                {g.items.map((f) => (
                  <tr key={f.name}>
                    <th scope="row">{f.name}</th>
                    <td className="c"><Mark on={f.plan !== 'premium'} label={f.plan === 'partial' ? f.free : null} /></td>
                    <td className="c p"><Mark on label={f.plan === 'partial' ? f.premium : null} /></td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
      <p className="fine">Payments are in test mode. No card is needed and nothing is charged.</p>
    </div>
  )
}
