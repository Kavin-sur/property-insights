// Thin client for the FastAPI backend. Errors carry the backend's validation code and field.
// Sign-in uses an HttpOnly session cookie set by the server, so no token is kept in JavaScript.
export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || body?.detail || `Request failed (${status})`)
    this.status = status
    this.code = body?.code
    this.field = body?.field
    this.suggestions = body?.suggestions || []
  }
}

async function send(path, { json, ...options } = {}) {
  const headers = { ...(options.headers || {}) }
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(json)
  }
  try {
    return await fetch(path, { credentials: 'same-origin', ...options, headers })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError(0, { message: 'Cannot reach the prediction service. Check that the backend is running.' })
  }
}

async function fail(res) {
  const body = await res.json().catch(() => null)
  // FastAPI's own validation errors arrive as {detail: [...]}
  if (Array.isArray(body?.detail)) {
    const d = body.detail[0]
    throw new ApiError(res.status, { message: d.msg, field: d.loc?.[d.loc.length - 1], code: 'invalid_input' })
  }
  throw new ApiError(res.status, body)
}

async function request(path, options) {
  const res = await send(path, options)
  if (!res.ok) await fail(res)
  return res.status === 204 ? null : res.json()
}

const qs = (params) => new URLSearchParams(params.flatMap(([k, v]) => (v === undefined || v === null || v === '' ? [] : [[k, v]]))).toString()

// ---------------------------------------------------------------- predictions
export const getMeta = () => request('/api/meta')
export const searchAddresses = (q, signal) => request(`/api/addresses?q=${encodeURIComponent(q)}`, { signal })
export const getBlock = (address, signal) => request(`/api/blocks/${encodeURIComponent(address)}`, { signal })
export const getOutlook = (scenario) => request(`/api/outlook?scenario=${encodeURIComponent(scenario)}`)
export const getScenarios = () => request('/api/scenarios')
export const getExample = () => request('/api/example')
export const createPrediction = (payload) => request('/api/predictions', { method: 'POST', json: payload })
export const getPrediction = (id) => request(`/api/predictions/${encodeURIComponent(id)}`)

// Fetches the PDF and hands it to the browser as a download.
export async function downloadReport(id) {
  const res = await send(`/api/predictions/${encodeURIComponent(id)}/report.pdf`)
  if (!res.ok) await fail(res)
  const blob = await res.blob()
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || 'property-insights-report.pdf'
  const url = URL.createObjectURL(blob)
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// ---------------------------------------------------------------- accounts
export const getMe = () => request('/api/auth/me')
export const login = (email, password, remember) => request('/api/auth/login', { method: 'POST', json: { email, password, remember } })
export const register = (name, email, password) => request('/api/auth/register', { method: 'POST', json: { name, email, password } })
export const logout = () => request('/api/auth/logout', { method: 'POST' })
export const changePassword = (current_password, new_password) =>
  request('/api/account/password', { method: 'POST', json: { current_password, new_password } })
// A new idempotency key per attempt; a network retry of the same attempt would reuse it.
export const subscribe = (scenario, request_key = crypto.randomUUID()) =>
  request('/api/subscription', { method: 'POST', json: { scenario, request_key } })
export const getPayments = () => request('/api/subscription/payments')
export const cancelSubscription = () => request('/api/subscription/cancel', { method: 'POST' })

// ---------------------------------------------------------------- saved predictions and comparison
export const savePrediction = (prediction_id, label) => request('/api/saved', { method: 'POST', json: { prediction_id, label } })
export const relabelSaved = (id, label) => request(`/api/saved/${encodeURIComponent(id)}`, { method: 'PATCH', json: { label } })
export const listSaved = () => request('/api/saved')
export const deleteSaved = (id) => request(`/api/saved/${encodeURIComponent(id)}`, { method: 'DELETE' })
export const getTowns = () => request('/api/towns')
export const compareTowns = (towns, flatType) =>
  request(`/api/compare/towns?${qs([...towns.map((t) => ['town', t]), ['flat_type', flatType]])}`)
export const compareSaved = (ids) => request(`/api/compare/saved?${qs(ids.map((i) => ['id', i]))}`)

// ---------------------------------------------------------------- admin
export const adminOverview = () => request('/api/admin/overview')
export const adminUsers = () => request('/api/admin/users')
export const adminUpdateUser = (id, changes) => request(`/api/admin/users/${encodeURIComponent(id)}`, { method: 'PATCH', json: changes })
export const adminModels = () => request('/api/admin/models')
export const adminActivateModel = (model_id) => request('/api/admin/models/activate', { method: 'POST', json: { model_id } })

// ---------------------------------------------------------------- formatting
export const sgd = (n) => 'S$' + Math.round(n).toLocaleString('en-SG')
export const sgdK = (n) => 'S$' + Math.round(n / 1000).toLocaleString('en-SG') + 'k'
export const signed = (n) => (n >= 0 ? '+' : '−') + sgd(Math.abs(n))
export const pct = (n, d = 1) => `${(n * 100).toFixed(d)}%`
export const titleCase = (s) => s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())
export const flatLabel = (t) => titleCase(t).replace(' Room', '-room')
export const storeyLabel = (r) => r.split(' TO ').map(Number).join(' to ')
export const dateLabel = (iso) => new Date(iso).toLocaleDateString('en-SG', { day: 'numeric', month: 'short', year: 'numeric' })
export const initials = (name) => (name.match(/\p{L}+/gu) || ['?']).slice(0, 2).map((w) => w[0].toUpperCase()).join('')
