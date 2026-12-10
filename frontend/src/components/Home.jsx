import { useState } from 'react'
import { MiniTimeline, BlockArt, NoteArt } from './art'
import { useHomeData } from '../useHomeData'
import { FactorBars, HdbArt } from './ui'
import { NOTES } from '../notes'
import { sgd, sgdK, titleCase, flatLabel, storeyLabel } from '../api'

const GITHUB = 'https://github.com/Kavin-sur/property-insights'
const BLUE = 'var(--blue)', CORAL = 'var(--dn)'

// Each row reflects the market research in Section 4 of the requirement specification.
const COMPARE = [
  ['One figure, or a range for the whole town', 'A price for your flat, with a 90% range'],
  ['Reasons described in general terms, if at all', 'What each feature adds or takes away, in dollars'],
  ['Today’s value only', 'Predictions 1, 3, 5 and 10 years ahead'],
  ['No view of how the economy could change it', 'Six economic scenarios to compare'],
  ['A valuation that leads to a seller’s agent', 'No agent and no sign-up needed to get a prediction'],
]

const SOURCES = [
  ['HDB', 'Resale prices from 2017 and the Resale Price Index'],
  ['data.gov.sg', 'Flats completed each year and planning areas'],
  ['URA', 'Master Plan 2025 rail station locations'],
  ['SingStat', 'One-year Treasury bill yields, from MAS'],
  ['World Bank', 'GDP, inflation and population'],
  ['LTA', 'Opening dates of new MRT stations'],
]

export default function Home({ meta, onLookup }) {
  const [q, setQ] = useState('')
  const { ex, block, outlook } = useHomeData()
  const base = ex?.future[0], alt = ex?.future[1]
  const bt = meta.model.outlook.backtest
  const u = ex?.inputs_used
  const submit = (e) => { e.preventDefault(); if (q.trim()) onLookup(q.trim()) }
  const [featured, ...others] = NOTES

  return (
    <div className="home">
      {/* ------------------------------------------------ hero */}
      <section className="h-hero h-wrap">
        <div className="h-hero-text">
          <h1 className="h-h1">What your HDB flat is worth today,<br /> and in ten years</h1>
          <p className="h-lede">Enter a block or postal code. We estimate today’s resale price from {meta.model.data_period.sales.toLocaleString('en-SG')} recorded sales, then project it 1, 3, 5 and 10 years ahead under the economic outlook you choose.</p>
          <form className="h-lookup" onSubmit={submit}>
            <label htmlFor="home-q">Postal code or block and street</label>
            <div className="h-field">
              <input id="home-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. 520275" autoComplete="off" />
              <button className="pill primary" type="submit">Predict</button>
            </div>
            <div className="h-tries">Try {['520275', '683297', '822270'].map((p) => <button key={p} type="button" onClick={() => onLookup(p)}>{p}</button>)}</div>
          </form>
          <div className="h-second">
            <a className="pill line" href="#/notes/testing">How predictions are made</a>
            <span className="h-trust">Built on HDB resale records and the HDB Resale Price Index, with economic data from SingStat and MAS.</span>
          </div>
        </div>
        <div className="h-hero-media field-sun">
          <figure className="h-frame">
            <figcaption className="h-frame-bar">Example prediction, as the model returns it</figcaption>
            {ex ? (
              <div className="h-card">
                <p className="h-addr">{titleCase(u.address)}, Singapore {u.postal_code}</p>
                <p className="h-spec">{flatLabel(u.flat_type)}, {u.floor_area_sqm} sqm, storeys {storeyLabel(u.storey_range)}, {Math.floor(u.remaining_lease_years)} years of lease left</p>
                <div className="h-now">
                  <div><span className="k">Estimated price today</span><div className="v">{sgd(ex.estimated_price)}</div></div>
                  <div className="r">90% range<br />{sgd(ex.lower_bound)} to {sgd(ex.upper_bound)}</div>
                </div>
                <MiniTimeline today={ex.estimated_price} series={[{ name: 'Baseline', color: BLUE, points: base.horizons }]} />
                <div className="h-hz">
                  {base.horizons.map((h) => <div key={h.years}><span className="k">{h.years} {h.years === 1 ? 'year' : 'years'}</span><b>{sgdK(h.predicted_price)}</b></div>)}
                </div>
                <p className="h-note">Baseline outlook. The shaded 90% range widens the further ahead it looks.</p>
              </div>
            ) : <div className="h-card h-wait"><span className="loading" /> Loading the example</div>}
          </figure>
        </div>
      </section>

      <section className="h-wrap">
        <div className="h-figures">
          <div><b>{(meta.model.metrics.mape * 100).toFixed(1)}%</b><span>typical error on today’s price, tested on {meta.model.metrics.test_sales.toLocaleString('en-SG')} unseen sales</span></div>
          <div><b>{bt['5'].mean_abs_error_pct}%</b><span>typical error of 5‑year market forecasts since 2005, against {bt['5'].average_growth_mean_abs_error_pct}% for long-run average growth</span></div>
          <div><b>51</b><span>new MRT stations since 2022, each counted from its opening date</span></div>
          <div><b>{meta.scenarios.length}</b><span>economic scenarios, from higher interest rates to more new flats</span></div>
        </div>
      </section>

      {/* ------------------------------------------------ comparison */}
      <section className="h-band h-wrap">
        <div className="h-head">
          <h2 className="h-h2">What other valuation pages leave out</h2>
          <p className="h-intro">We reviewed five Singapore property portals before building this. None of them predicted future prices.</p>
        </div>
        <div className="h-compare">
          <div className="h-col field-wash">
            <h3>The portals we reviewed</h3>
            <ul>{COMPARE.map(([a]) => <li key={a}><span className="mk no" aria-hidden="true">–</span>{a}</li>)}</ul>
          </div>
          <div className="h-col field-sky">
            <h3>Property Insights</h3>
            <ul>{COMPARE.map(([, b]) => <li key={b}><span className="mk yes" aria-hidden="true">✓</span>{b}</li>)}</ul>
          </div>
        </div>
        <p className="h-small">SRX, EdgeProp, PropertyNet, Mogul and PropertyGuru, reviewed in 2026. Not every portal has every gap: PropertyNet shows a town-level range, and PropertyGuru describes its factors in general terms.</p>
      </section>

      {/* ------------------------------------------------ data sources */}
      <section className="h-wrap h-sources-wrap">
        <p className="h-cap">Every figure on this site comes from public data</p>
        <div className="h-sources">
          {SOURCES.map(([n, d]) => <div key={n}><b>{n}</b><span>{d}</span></div>)}
        </div>
      </section>

      {/* ------------------------------------------------ features */}
      <section className="h-band h-wrap">
        <h2 className="h-h2 h-mb">Three things it does differently</h2>
        <div className="h-feature">
          <div className="h-fmedia field-mint">
            <div className="h-frame">{ex && <div className="h-card"><p className="h-k">What sets today’s price, {titleCase(u.address)}</p><FactorBars items={ex.factors.slice(0, 5)} details={false} /></div>}</div>
          </div>
          <div className="h-ftext">
            <h3>Today’s price, with the reasons</h3>
            <p>The valuation model learned from every HDB resale since 2017. For each flat it shows a price, a range that held for {Math.round(meta.model.metrics.interval_observed_coverage * 100)}% of recent sales, and how much each feature adds or takes away, from remaining lease to distance to the MRT.</p>
            <a className="h-link" href="#/predict">Get today’s price</a>
          </div>
        </div>
        <div className="h-feature flip">
          <div className="h-fmedia field-lilac">
            <div className="h-frame">{ex && <div className="h-card"><p className="h-k">Same flat, two economies</p><MiniTimeline today={ex.estimated_price} series={[{ name: 'Baseline', color: BLUE, points: base.horizons }, { name: alt.scenario_name, color: CORAL, points: alt.horizons }]} showLegend /></div>}</div>
          </div>
          <div className="h-ftext">
            <h3>Ten years ahead, under the economy you pick</h3>
            <p>Prices follow household incomes over the long run, and move with population, interest rates, new supply and cooling measures along the way. Compare the baseline with higher rates, a slowdown or stronger growth, and see which factor moves the price most.</p>
            <a className="h-link" href="#/outlook">Compare scenarios</a>
          </div>
        </div>
        <div className="h-feature">
          <div className="h-fmedia field-sky">
            <div className="h-frame">{block && <div className="h-card"><p className="h-k">{titleCase(block.address)}, Singapore {block.postal_code}</p><BlockArt block={block} /></div>}</div>
          </div>
          <div className="h-ftext">
            <h3>Only what exists in your block</h3>
            <p>Choose an address and the form offers only the flat types sold there and storeys up to the highest one recorded. Announced MRT stations count from their opening dates, so a flat near the Jurong Region Line gains when its station opens, not before.</p>
            <a className="h-link" href="#/notes/mrt">What a new station adds</a>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------ use it your way */}
      <section className="h-wrap">
        <div className="h-api">
          <div className="h-api-main">
            <h2 className="h-h2">Use it your way</h2>
            <p>The website runs on an open API. The same request it makes when you choose a block:</p>
            <div className="h-cmd"><code>GET /api/blocks/520275</code><CopyButton text={`${window.location.origin}/api/blocks/520275`} /></div>
          </div>
          <ul className="h-api-links">
            <li><a href="#/predict"><b>Web app</b><span>Predict a flat in the browser</span></a></li>
            <li><a href="/docs"><b>API reference</b><span>Every endpoint, with examples</span></a></li>
            <li><a href={GITHUB}><b>Source code</b><span>Models, data pipeline and website</span></a></li>
          </ul>
        </div>
      </section>

      {/* ------------------------------------------------ notes */}
      <section className="h-band h-wrap">
        <div className="h-head row">
          <h2 className="h-h2">Notes on the method</h2>
          <a className="h-link" href="#/notes">All notes</a>
        </div>
        <a className="h-featured" href={`#/notes/${featured.id}`}>
          <div className={`h-fimg field-${featured.field}`}><div className="h-frame"><div className="h-card"><NoteArt note={featured} ex={ex} block={block} outlook={outlook} /></div></div></div>
          <div className="h-ftext">
            <p className="h-meta">{featured.date}, {featured.minutes} min read</p>
            <h3>{featured.title}</h3>
            <p>{featured.summary}</p>
          </div>
        </a>
        <div className="h-others">
          {others.map((n) => (
            <a key={n.id} className="h-other" href={`#/notes/${n.id}`}>
              <div className={`h-oimg field-${n.field}`}><div className="h-frame"><div className="h-card"><NoteArt note={n} ex={ex} block={block} outlook={outlook} /></div></div></div>
              <div><p className="h-meta">{n.date}, {n.minutes} min read</p><h3>{n.title}</h3><p>{n.summary}</p></div>
            </a>
          ))}
        </div>
      </section>

      {/* ------------------------------------------------ closing */}
      <section className="h-wrap h-close-wrap">
        <div className="h-close field-coral">
          <div className="h-close-text">
          <h2 className="h-h2">See where your flat is heading</h2>
          <p>It takes a postal code and a few seconds. The free plan covers today’s price and the next five years; switch the demo plan to Premium to try the 10-year view and every scenario.</p>
          <div className="h-close-acts">
            <a className="pill dark" href="#/predict">Predict my flat</a>
            <a className="pill line" href="#/outlook">Explore the market outlook</a>
          </div>
          </div>
          <div className="h-close-art"><HdbArt /></div>
        </div>
      </section>
    </div>
  )
}

function CopyButton({ text }) {
  const [done, setDone] = useState(false)
  const copy = () => {
    navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1600) }).catch(() => {})
  }
  return <button type="button" className="h-copy" onClick={copy} aria-live="polite">{done ? 'Copied' : 'Copy'}</button>
}
