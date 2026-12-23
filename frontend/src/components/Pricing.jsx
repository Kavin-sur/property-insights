import { featureGroups } from '../features'

const Tick = ({ on, label }) => (on
  ? <span className="pr-yes" aria-label={`Included${label ? `: ${label}` : ''}`}>{label || <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.5" /></svg>}</span>
  : <span className="pr-no" aria-label="Not included">–</span>)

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
        <div className="tbl-scroll">
          <table className="tbl pr-table">
            <caption className="sr">Features in each plan</caption>
            <thead><tr><th scope="col">Feature</th><th scope="col" className="c">Registered</th><th scope="col" className="c">Premium</th></tr></thead>
            {featureGroups().map((g) => (
              <tbody key={g.id}>
                <tr className="pr-group"><th colSpan="3" scope="colgroup">{g.title}</th></tr>
                {g.items.map((f) => (
                  <tr key={f.name}>
                    <th scope="row">{f.name}</th>
                    <td className="c"><Tick on={f.plan !== 'premium'} label={f.plan === 'partial' ? f.free : null} /></td>
                    <td className="c"><Tick on label={f.plan === 'partial' ? f.premium : null} /></td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
      <p className="fine">Without an account you can read these pages, the notes on the method and one example flat. Entering an address needs a free account, so every lookup belongs to a verified user. Payments are in test mode: no card is needed and nothing is charged.</p>
    </div>
  )
}
