import { sgd } from '../api'

// Diverging bar list of SHAP factor effects, largest first (FR-04).
// Plain HTML rather than a chart library so it stays readable on phones.
export default function FactorsChart({ factors }) {
  const shown = factors.filter((f) => Math.abs(f.effect_sgd) >= 500)
  const max = Math.max(...shown.map((f) => Math.abs(f.effect_sgd)), 1)
  return (
    <ul className="space-y-3">
      {shown.map((f) => {
        const up = f.effect_sgd >= 0
        const w = `${(Math.abs(f.effect_sgd) / max) * 50}%`
        return (
          <li key={f.name}>
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="font-medium text-stone-800">{f.name}</span>
              <span className={`shrink-0 font-semibold tabular-nums ${up ? 'text-brand-700' : 'text-[#a24a39]'}`}>
                {up ? '+' : '−'}{sgd(Math.abs(f.effect_sgd))}
              </span>
            </div>
            <div className="relative mt-1 h-2 rounded-full bg-stone-100" aria-hidden="true">
              <div className="absolute inset-y-0 left-1/2 w-px bg-stone-400" />
              <div className={`absolute inset-y-0 rounded-full ${up ? 'left-1/2 bg-brand-600' : 'right-1/2 bg-[#b45845]'}`} style={{ width: w }} />
            </div>
            <p className="mt-1 text-xs text-stone-500">{f.detail}</p>
          </li>
        )
      })}
    </ul>
  )
}
