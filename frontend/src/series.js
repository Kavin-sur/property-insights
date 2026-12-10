// Timeline series: one line and range band per scenario; the baseline is always blue, the alternative orange.
const BASE = { color: 'var(--iris)', band: 'var(--iris-soft)' }
const ALT = { color: 'var(--alt)', band: 'var(--alt-soft)' }

export const seriesFor = (future) =>
  future.map((s, i) => ({ name: s.scenario_name, ...(i === 0 ? BASE : ALT), points: s.horizons.filter((h) => h.available) }))
