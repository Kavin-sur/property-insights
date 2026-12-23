import { useEffect, useRef } from 'react'
import { featureGroups, PLAN_LABEL } from '../features'
import { useHomeData } from '../useHomeData'
import { MiniTimeline, BlockArt } from './art'
import { FactorBars } from './ui'
import Pricing from './Pricing'
import { sgd, signed, titleCase } from '../api'

const PlanTag = ({ f }) => (
  <span className={`ftag ${f.plan}`}>{f.plan === 'partial' ? `${f.free} free, ${f.premium.toLowerCase()} with Premium` : PLAN_LABEL[f.plan]}</span>
)

// A real output for each group, from the fixed public example, so visitors see what they will get.
function Showcase({ id, ex, block }) {
  if (!ex) return <div className="h-card h-wait"><span className="loading" /> Loading the example</div>
  const u = ex.inputs_used
  if (id === 'today') return <div className="h-card"><p className="h-k">{titleCase(u.address)}: {sgd(ex.estimated_price)} today</p><FactorBars items={ex.factors.slice(0, 4)} details={false} round /></div>
  if (id === 'future') return <div className="h-card"><p className="h-k">Same flat, two economies</p><MiniTimeline today={ex.estimated_price} series={[{ name: 'Baseline', color: 'var(--blue)', points: ex.future[0].horizons }, { name: ex.future[1].scenario_name, color: 'var(--dn)', points: ex.future[1].horizons }]} showLegend /></div>
  if (id === 'plan' && block) return <div className="h-card"><p className="h-k">{titleCase(block.address)}, near a new MRT line</p><BlockArt block={block} /></div>
  if (id === 'details') {
    const d = ex.details_example
    if (!d) return null
    const name = (it) => `${it.category}: ${it.quantity > 1 ? `${it.quantity} ${it.unit_label}` : it.option}${it.year_done ? ` (${it.year_done})` : ''}`
    return (
      <div className="h-card">
        <p className="h-k">Extra details on the example flat</p>
        <table className="tbl xd-tbl"><tbody>
          <tr><td>Model’s estimate</td><td className="r">{sgd(d.model_estimate)}</td></tr>
          {d.items.map((it) => <tr key={it.option_id}><td>{name(it)}</td><td className={`r ${it.effect_sgd >= 0 ? 'up' : 'dn'}`}>{signed(it.effect_sgd)}</td></tr>)}
          <tr className="you"><td>Your estimate</td><td className="r">{sgd(d.estimated_price)}</td></tr>
        </tbody></table>
      </div>
    )
  }
  return null
}

export default function FeaturesPage({ meta, user, focus }) {
  const { ex, block } = useHomeData()
  const FEATURE_GROUPS = featureGroups()
  const pricing = useRef(null)
  useEffect(() => { if (focus === 'pricing') pricing.current?.scrollIntoView({ block: 'start' }) }, [focus])
  return (
    <div className="home feat">
      <section className="h-wrap feat-head">
        <h1 className="h-h1">Everything Property Insights does</h1>
        <p className="h-lede">From what a flat is worth today to where its price could be in ten years, and a dashboard that follows your plans. Most of it is free with an account.</p>
        <nav className="feat-jump" aria-label="Feature groups">
          {FEATURE_GROUPS.map((g) => <button key={g.id} type="button" onClick={() => document.getElementById(`fg-${g.id}`)?.scrollIntoView({ block: 'start' })}><i className={`field-${g.field}`} />{g.title}</button>)}
          <button type="button" onClick={() => pricing.current?.scrollIntoView({ block: 'start' })}><i style={{ background: 'var(--coral)' }} />Plans and pricing</button>
        </nav>
      </section>

      {FEATURE_GROUPS.map((g, i) => (
        <section key={g.id} id={`fg-${g.id}`} className={`h-wrap fg${i % 2 ? ' flip' : ''}`}>
          <div className="fg-text">
            <h2 className="h-h2">{g.title}</h2>
            <p className="h-intro">{g.intro}</p>
            <ul className="fg-list">
              {g.items.map((f) => (
                <li key={f.name}><div className="fg-top"><b>{f.name}</b><PlanTag f={f} /></div><p>{f.text}</p></li>
              ))}
            </ul>
          </div>
          {g.id !== 'trust' ? (
            <div className={`h-fmedia field-${g.field}`}><div className="h-frame"><Showcase id={g.id} ex={ex} block={block} /></div></div>
          ) : (
            <div className={`h-fmedia field-${g.field} fg-figs`}>
              <div><b>{(meta.model.metrics.mape * 100).toFixed(1)}%</b><span>typical error on today’s price, on {meta.model.metrics.test_sales.toLocaleString('en-SG')} sales the model never saw</span></div>
              <div><b>Monthly</b><span>new HDB sales and price index figures added automatically</span></div>
              <div><b>6 digits</b><span>emailed code to verify every new account</span></div>
            </div>
          )}
        </section>
      ))}

      <section className="h-wrap h-band" ref={pricing} id="pricing">
        <div className="h-head">
          <h2 className="h-h2">Plans and pricing</h2>
          <p className="h-intro">Start with a free account. Upgrade when you want the long view.</p>
        </div>
        <Pricing meta={meta} user={user} />
      </section>
    </div>
  )
}
