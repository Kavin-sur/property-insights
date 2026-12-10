// Thin client for the FastAPI backend. Errors carry the backend's validation code and field.
export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || body?.detail || `Request failed (${status})`)
    this.status = status
    this.code = body?.code
    this.field = body?.field
    this.suggestions = body?.suggestions || []
  }
}

async function request(path, { plan, ...options } = {}) {
  const headers = { ...(options.headers || {}) }
  if (plan === 'premium') headers['X-Demo-Plan'] = 'premium'
  let res
  try {
    res = await fetch(path, { credentials: 'same-origin', ...options, headers })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError(0, { message: 'Cannot reach the prediction service. Check that the backend is running.' })
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    // FastAPI's own validation errors arrive as {detail: [...]}
    if (Array.isArray(body?.detail)) {
      const d = body.detail[0]
      throw new ApiError(res.status, { message: d.msg, field: d.loc?.[d.loc.length - 1], code: 'invalid_input' })
    }
    throw new ApiError(res.status, body)
  }
  return body
}

export const getMeta = () => request('/api/meta')
export const searchAddresses = (q, signal) => request(`/api/addresses?q=${encodeURIComponent(q)}`, { signal })
export const getBlock = (address, signal) => request(`/api/blocks/${encodeURIComponent(address)}`, { signal })
export const getOutlook = (scenario, plan) => request(`/api/outlook?scenario=${encodeURIComponent(scenario)}`, { plan })
export const createPrediction = (payload, plan) =>
  request('/api/predictions', { method: 'POST', plan, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })

export const sgd = (n) => 'S$' + Math.round(n).toLocaleString('en-SG')
export const sgdK = (n) => 'S$' + Math.round(n / 1000).toLocaleString('en-SG') + 'k'
export const signed = (n) => (n >= 0 ? '+' : '−') + sgd(Math.abs(n))
export const pct = (n, d = 1) => `${(n * 100).toFixed(d)}%`
export const titleCase = (s) => s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())
export const flatLabel = (t) => titleCase(t).replace(' Room', '-room')
export const storeyLabel = (r) => r.split(' TO ').map(Number).join(' to ')
export const getScenarios = (plan) => request('/api/scenarios', { plan })
export const getExample = () => request('/api/example')
