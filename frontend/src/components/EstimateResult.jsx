import { pct, sgd } from '../api'
import FactorsChart from './FactorsChart'

const title = (s) => s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())
const Card = ({ children, className = '' }) => <section className={`rounded-xl border border-stone-200 bg-white p-5 shadow-sm ${className}`}>{children}</section>
const H = ({ children }) => <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-500">{children}</h3>

function RangeBar({ low, mid, high }) {
  const pad = (high - low) * 0.25
  const lo = low - pad, hi = high + pad
  const pos = (v) => `${((v - lo) / (hi - lo)) * 100}%`
  return (
    <div className="mt-6">
      <div className="relative h-2.5 rounded-full bg-stone-100">
        <div className="absolute h-2.5 rounded-full bg-brand-100" style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }} />
        <div className="absolute -top-1.5 h-5.5 w-1 -translate-x-1/2 rounded bg-brand-700" style={{ left: pos(mid) }} />
      </div>
      <div className="relative mt-2 h-5 text-xs text-stone-600">
        <span className="absolute -translate-x-1/2" style={{ left: pos(low) }}>{sgd(low)}</span>
        <span className="absolute -translate-x-1/2" style={{ left: pos(high) }}>{sgd(high)}</span>
      </div>
    </div>
  )
}

export default function EstimateResult({ result, onReset }) {
  const u = result.inputs_used
  const m = result.model.metrics
  const asOf = new Date(result.model.market_level_month + '-01').toLocaleDateString('en-SG', { month: 'long', year: 'numeric' })
  const rows = [
    ['Address', u.address], ['Town', title(u.town)], ['Flat type', title(u.flat_type)],
    ['Floor area', `${u.floor_area_sqm} sqm`], ['Storey', u.storey_range.toLowerCase()],
    ['Flat model', u.flat_model + (u.flat_model_defaulted ? ' (block default)' : '')],
    ['Lease', `From ${u.lease_commence_year} · about ${Math.round(u.remaining_lease_years)} years left` + (u.lease_defaulted ? ' (recorded)' : '')],
    ['Nearest MRT', `${result.location.nearest_mrt.replace(' MRT Station', '')} · ${result.location.dist_mrt_km} km`],
  ]
  return (
    <div className="space-y-5">
      <Card className="border-brand-100">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-stone-500">Estimated market value</p>
            <p className="mt-1 text-4xl font-bold tracking-tight text-stone-900">{sgd(result.estimated_price)}</p>
            <p className="mt-1.5 text-sm text-stone-600">
              {pct(result.coverage_level, 0)} prediction range: <span className="font-medium text-stone-800">{sgd(result.lower_bound)} – {sgd(result.upper_bound)}</span>
            </p>
            <p className="mt-0.5 text-xs text-stone-500">At the {asOf} market level</p>
          </div>
          <button onClick={onReset} className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-medium hover:border-stone-400">New estimate</button>
        </div>
        <RangeBar low={result.lower_bound} mid={result.estimated_price} high={result.upper_bound} />
        {u.warnings.length > 0 && (
          <ul className="mt-4 space-y-1 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {u.warnings.map((w) => <li key={w}>⚠ {w}</li>)}
          </ul>
        )}
        <div className="mt-5 flex flex-wrap gap-2 border-t border-stone-100 pt-4">
          {[['Save estimate', 'Needs an account'], ['Download PDF report', 'Premium'], ['Ask the AI assistant', 'Premium']].map(([l, tag]) => (
            <button key={l} disabled title="Not part of this prototype"
              className="cursor-not-allowed rounded-lg border border-dashed border-stone-300 px-3 py-1.5 text-sm text-stone-400">
              {l} <span className="ml-1 rounded bg-stone-100 px-1.5 py-0.5 text-[11px] font-medium text-stone-500">{tag}</span>
            </button>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <H>What drives this estimate</H>
          <p className="mb-2 text-sm text-stone-600">
            Starting from the model's average resale price of {sgd(result.baseline_price)}, each bar shows how much a factor raises (green) or lowers (red) this flat's estimate.
          </p>
          <FactorsChart factors={result.factors} />
          <p className="mt-4 text-xs text-stone-500">Calculated with SHAP. The effects describe how the model behaves, not proof of cause.</p>
        </Card>
        <Card className="lg:col-span-2">
          <H>Property details used</H>
          <dl className="divide-y divide-stone-100 text-sm">
            {rows.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-stone-500">{k}</dt><dd className="text-right font-medium text-stone-800">{v}</dd></div>
            ))}
          </dl>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <H>Recent sales in this block</H>
          {result.comparables.length === 0 ? (
            <p className="text-sm text-stone-500">No {title(u.flat_type)} sales in this block in the last two years of data.</p>
          ) : (
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-stone-500"><th className="pb-2 font-medium">Month</th><th className="pb-2 font-medium">Storey</th><th className="pb-2 font-medium">Area</th><th className="pb-2 text-right font-medium">Price</th></tr></thead>
              <tbody className="divide-y divide-stone-100">
                {result.comparables.map((c, i) => (
                  <tr key={i}><td className="py-2">{c.month}</td><td>{c.storey_range.toLowerCase()}</td><td>{c.floor_area_sqm} sqm</td><td className="text-right font-medium">{sgd(c.resale_price)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card className="lg:col-span-2">
          <H>Model performance</H>
          <p className="mb-3 text-xs text-stone-500">Tested on {m.test_sales.toLocaleString()} HDB sales from {m.test_period} that the model never saw.</p>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            {[
              ['Typical error', `${pct(m.mape)} (${sgd(m.mae_sgd)})`],
              ['Within 10% of price', pct(m.within_10pct, 0)],
              ['Simple baseline error', pct(m.baseline_mape)],
              [`${pct(m.interval_nominal_coverage, 0)} range held`, pct(m.interval_observed_coverage)],
            ].map(([k, v]) => (
              <div key={k} className="rounded-lg bg-stone-50 p-3"><dt className="text-xs text-stone-500">{k}</dt><dd className="mt-0.5 font-semibold text-stone-800">{v}</dd></div>
            ))}
          </dl>
          <p className="mt-3 text-xs text-stone-500">
            Model {result.model.model_id} ({result.model.algorithm}) · trained on {result.model.data_period.sales.toLocaleString()} sales, {result.model.data_period.start} to {result.model.data_period.end}.
            Baseline = median price for the same town and flat type.
          </p>
        </Card>
      </div>

      <Card className="bg-stone-50">
        <H>Limitations</H>
        <ul className="list-disc space-y-1 pl-5 text-sm text-stone-600">
          {result.limitations.map((l) => <li key={l}>{l}</li>)}
        </ul>
      </Card>
    </div>
  )
}
