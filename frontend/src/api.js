// Thin client for the FastAPI backend. Errors carry the backend's validation code and field.
// Sign-in uses an HttpOnly session cookie set by the server, so no token is kept in JavaScript.
export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || body?.detail || 'Something went wrong on our side. Please try again.')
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
    throw new ApiError(0, { message: 'We cannot reach Property Insights right now. Check your connection and try again.' })
  }
}

async function fail(res) {
  const body = await res.json().catch(() => null)
  // FastAPI's own validation errors arrive as {detail: [...]}
  if (Array.isArray(body?.detail)) {
    const d = body.detail[0]
    throw new ApiError(res.status, { message: 'One of the answers is missing or not valid. Check the form and try again.', field: d.loc?.[d.loc.length - 1], code: 'invalid_input' })
  }
  // the session expired or was ended from another device: the app sends the user to log in, then back here
  if (body?.code === 'login_required') window.dispatchEvent(new Event('session-ended'))
  throw new ApiError(res.status, body)
}

async function request(path, options) {
  const res = await send(path, options)
  if (!res.ok) await fail(res)
  return res.status === 204 ? null : res.json()
}

const qs = (params) => new URLSearchParams(params.flatMap(([k, v]) => (v === undefined || v === null || v === '' ? [] : [[k, v]]))).toString()

// ---------------------------------------------------------------- predictions
// Settings and model facts from the server (/api/meta), filled once before any page is drawn. Figures on the pages are
// read from here, never typed in, so they follow the live models, the data and the server's settings.
export const site = {}
export const getMeta = () => request('/api/meta').then((m) => {
  Object.assign(site, m)
  Object.assign(CHOICE_LABELS.budget_range, m.profile_choices.budget_labels)
  return m
})
export const searchAddresses = (q, signal) => request(`/api/addresses?q=${encodeURIComponent(q)}`, { signal })
export const getBlock = (address, signal) => request(`/api/blocks/${encodeURIComponent(address)}`, { signal })
export const getOutlook = (scenario) => request(`/api/outlook?scenario=${encodeURIComponent(scenario)}`)
export const getScenarios = () => request('/api/scenarios')
export const getExample = () => request('/api/example')
export const createPrediction = (payload) => request('/api/predictions', { method: 'POST', json: payload })
export const listProperties = () => request('/api/properties')
const propUrl = (id, act = '') => `/api/properties/${encodeURIComponent(id)}${act}`
export const addProperty = (body) => request('/api/properties', { method: 'POST', json: body })
export const getProperty = (id) => request(propUrl(id))
export const updateProperty = (id, changes) => request(propUrl(id), { method: 'PATCH', json: changes })
export const predictProperty = (id, inputs) => request(propUrl(id, '/predict'), { method: 'POST', json: inputs ? { inputs } : {} })
export const removeProperty = (id) => request(propUrl(id), { method: 'DELETE' })
export const comparableFlats = () => request('/api/compare/flats')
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
export const logout = () => request('/api/auth/logout', { method: 'POST' })
// Creating an account: 1) email a code, 2) check the code (returns a sign-up ticket), 3) details, profile and terms.
export const signupStart = (email) => request('/api/auth/signup/start', { method: 'POST', json: { email } })
export const signupVerify = (email, code) => request('/api/auth/signup/verify', { method: 'POST', json: { email, code } })
export const signupComplete = (body) => request('/api/auth/signup/complete', { method: 'POST', json: body })
export const forgotPassword = (email) => request('/api/auth/password/forgot', { method: 'POST', json: { email } })
export const resetPassword = (email, code, new_password) => request('/api/auth/password/reset', { method: 'POST', json: { email, code, new_password } })
// Demonstration mode only: the emails the site would have sent to an address
export const demoInbox = (email) => request(`/api/demo/inbox?email=${encodeURIComponent(email)}`)
export const changePassword = (current_password, new_password) =>
  request('/api/account/password', { method: 'POST', json: { current_password, new_password } })
export const updateProfile = (name, profile) => request('/api/account/profile', { method: 'PUT', json: { name, profile } })
export const deleteAccount = (password) => request('/api/account/delete', { method: 'POST', json: { password } })
export const getDashboard = () => request('/api/dashboard')
export const getCategories = () => request('/api/categories')
// A new idempotency key per attempt; a network retry of the same attempt would reuse it.
export const subscribe = (scenario, request_key = crypto.randomUUID()) =>
  request('/api/subscription', { method: 'POST', json: { scenario, request_key } })
export const getPayments = () => request('/api/subscription/payments')
export const cancelSubscription = () => request('/api/subscription/cancel', { method: 'POST' })
export const resumeSubscription = () => request('/api/subscription/resume', { method: 'POST' })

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
const userUrl = (id, act = '') => `/api/admin/users/${encodeURIComponent(id)}${act}`
export const adminUser = (id) => request(userUrl(id))
export const adminEditUser = (id, body) => request(userUrl(id), { method: 'PUT', json: body })
export const adminSendReset = (id) => request(userUrl(id, '/password-reset'), { method: 'POST' })
export const adminSignOutUser = (id) => request(userUrl(id, '/sign-out'), { method: 'POST' })
export const adminDeleteUser = (id, email) => request(userUrl(id, '/delete'), { method: 'POST', json: { confirm_email: email } })
export const adminCategories = () => request('/api/admin/categories')
export const adminAddCategory = (body) => request('/api/admin/categories', { method: 'POST', json: body })
export const adminEditCategory = (id, body) => request(`/api/admin/categories/${encodeURIComponent(id)}`, { method: 'PUT', json: body })
export const adminCategoryStatus = (id, status) => request(`/api/admin/categories/${encodeURIComponent(id)}`, { method: 'PATCH', json: { status } })
export const adminUpdates = () => request('/api/admin/updates')

// ---------------------------------------------------------------- formatting
export const sgd = (n) => 'S$' + Math.round(n).toLocaleString('en-SG')
export const sgdK = (n) => 'S$' + Math.round(n / 1000).toLocaleString('en-SG') + 'k'
export const signed = (n) => (n >= 0 ? '+' : '−') + sgd(Math.abs(n))
export const pct = (n, d = 1) => `${(n * 100).toFixed(d)}%`
export const count = (n) => n.toLocaleString('en-SG')
// [1, 3, 5, 10] -> '1, 3, 5 and 10'
export const listOf = (xs) => (xs.length < 2 ? String(xs[0] ?? '') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`)
export const monthLabel = (ym) => new Date(`${ym}-01T00:00:00`).toLocaleDateString('en-SG', { month: 'long', year: 'numeric' })
export const titleCase = (s) => s.toLowerCase().replace(/\b(\d*)([a-z])/g, (_, n, c) => n + c.toUpperCase()).replace(/(['’])S\b/g, '$1s')
export const flatLabel = (t) => titleCase(t).replace(' Room', '-room')
export const storeyLabel = (r) => r.split(' TO ').map(Number).join(' to ')
export const dateLabel = (iso) => new Date(iso).toLocaleDateString('en-SG', { day: 'numeric', month: 'short', year: 'numeric' })
export const initials = (name) => (name.match(/\p{L}+/gu) || ['?']).slice(0, 2).map((w) => w[0].toUpperCase()).join('')
export const townLabel = titleCase
// Profile choices as people read them
export const CHOICE_LABELS = {
  marital_status: { single: 'Single', engaged: 'Engaged', married: 'Married', divorced: 'Divorced', widowed: 'Widowed' },
  gender: { female: 'Female', male: 'Male', other: 'Other', prefer_not_to_say: 'Prefer not to say' },
  intent: { buying: 'Buying a flat', selling: 'Selling a flat', investing: 'Investing', exploring: 'Just exploring' },
  budget_range: { not_sure: 'Not sure yet' }, // the bands come from the server,
  household_size: { 1: '1 person', 2: '2 people', 3: '3 people', 4: '4 people', '5+': '5 or more' },
}
