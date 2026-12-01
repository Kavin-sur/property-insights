import { useState } from 'react'
import AddressInput from './AddressInput'

const title = (s) => s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())

function Field({ label, htmlFor, hint, error, children, optional }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1.5 block text-sm font-medium text-stone-700">
        {label} {optional && <span className="font-normal text-stone-400">(optional)</span>}
      </label>
      {children}
      {error ? <p className="mt-1 text-xs text-red-600">{error}</p> : hint ? <p className="mt-1 text-xs text-stone-500">{hint}</p> : null}
    </div>
  )
}

const selectCls = (err) =>
  `w-full rounded-lg border bg-white px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-brand-600/30 ${err ? 'border-red-400' : 'border-stone-300 focus:border-brand-600'}`

export default function EstimateForm({ meta, loading, serverError, onSubmit }) {
  const [type, setType] = useState('hdb')
  const [address, setAddress] = useState('')
  const [block, setBlock] = useState(null)   // selected suggestion
  const [flatType, setFlatType] = useState('')
  const [area, setArea] = useState('')
  const [storey, setStorey] = useState('')
  const [showMore, setShowMore] = useState(false)
  const [flatModel, setFlatModel] = useState('')
  const [lease, setLease] = useState('')
  const [errors, setErrors] = useState({})

  const unsupported = type !== 'hdb' ? meta.unsupported_property_types[type] : null
  const lim = flatType ? meta.area_limits[flatType] : null
  const fieldErr = (f) => errors[f] || (serverError?.field === f ? serverError.message : null)

  const validate = () => {
    const e = {}
    if (!block && address.trim().length < 3) e.address = 'Enter the block and street.'
    if (!flatType) e.flat_type = 'Choose a flat type.'
    const a = Number(area)
    if (!area) e.floor_area_sqm = 'Enter the floor area.'
    else if (!(a > 0)) e.floor_area_sqm = 'Floor area must be a positive number.'
    if (!storey) e.storey_range = 'Choose a storey range.'
    if (lease && !(Number(lease) >= 1960 && Number(lease) <= 2030)) e.lease_commence_year = 'Enter a year between 1960 and 2030.'
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const submit = (ev) => {
    ev.preventDefault()
    if (unsupported || !validate()) return
    onSubmit({
      property_type: type,
      address: block?.address || address,
      flat_type: flatType,
      floor_area_sqm: Number(area),
      storey_range: storey,
      flat_model: flatModel || null,
      lease_commence_year: lease ? Number(lease) : null,
    })
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      <Field label="Property type" htmlFor="ptype">
        <div id="ptype" role="radiogroup" className="grid grid-cols-3 gap-2">
          {[['hdb', 'HDB flat'], ['condo', 'Condominium'], ['landed', 'Landed']].map(([v, l]) => (
            <button
              type="button" key={v} role="radio" aria-checked={type === v} onClick={() => setType(v)}
              className={`rounded-lg border px-3 py-2 text-sm font-medium transition ${type === v ? 'border-brand-600 bg-brand-50 text-brand-700' : 'border-stone-300 bg-white text-stone-600 hover:border-stone-400'}`}
            >{l}</button>
          ))}
        </div>
      </Field>

      {unsupported && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900">
          <span className="font-medium">Not supported in this prototype.</span> {unsupported}
        </div>
      )}

      <fieldset disabled={!!unsupported} className="space-y-5 disabled:opacity-50">
        <Field label="Address" htmlFor="address" error={fieldErr('address')}
          hint={block ? `${title(block.town)} · recorded flat types: ${block.flat_types.map(title).join(', ')}` : 'Start typing a block number and street, then pick a suggestion.'}>
          <AddressInput
            value={address}
            error={fieldErr('address')}
            onChange={(v) => { setAddress(v); setBlock(null) }}
            onSelect={(h) => { setAddress(h.address); setBlock(h); if (!flatType && h.flat_types.length) setFlatType(h.flat_types[0]) }}
          />
          {serverError?.code === 'address_not_found' && serverError.suggestions.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {serverError.suggestions.map((s) => (
                <button type="button" key={s} onClick={() => { setAddress(s); setBlock({ address: s, town: '', flat_types: [] }) }}
                  className="rounded-full border border-stone-300 bg-white px-2.5 py-1 text-xs hover:border-brand-600">{s}</button>
              ))}
            </div>
          )}
        </Field>

        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Flat type" htmlFor="flat_type" error={fieldErr('flat_type')}>
            <select id="flat_type" value={flatType} onChange={(e) => setFlatType(e.target.value)} className={selectCls(fieldErr('flat_type'))}>
              <option value="">Select…</option>
              {meta.flat_types.map((f) => <option key={f} value={f}>{title(f)}</option>)}
            </select>
          </Field>
          <Field label="Floor area (sqm)" htmlFor="area" error={fieldErr('floor_area_sqm')}
            hint={lim ? `Usually ${Math.round(lim.min)}–${Math.round(lim.max)} sqm for this flat type` : ''}>
            <input id="area" type="number" inputMode="decimal" min="1" step="1" value={area} onChange={(e) => setArea(e.target.value)}
              placeholder="e.g. 92" className={selectCls(fieldErr('floor_area_sqm'))} />
          </Field>
        </div>

        <Field label="Storey range" htmlFor="storey" error={fieldErr('storey_range')}>
          <select id="storey" value={storey} onChange={(e) => setStorey(e.target.value)} className={selectCls(fieldErr('storey_range'))}>
            <option value="">Select…</option>
            {meta.storey_ranges.map((s) => <option key={s} value={s}>{s.toLowerCase()}</option>)}
          </select>
        </Field>

        <div>
          <button type="button" onClick={() => setShowMore((v) => !v)} className="text-sm font-medium text-brand-700 hover:underline">
            {showMore ? '− Hide' : '+ Add'} flat model and lease year
          </button>
          {showMore && (
            <div className="mt-3 grid gap-5 sm:grid-cols-2">
              <Field label="Flat model" htmlFor="flat_model" optional hint="Defaults to the most common model in this block." error={fieldErr('flat_model')}>
                <select id="flat_model" value={flatModel} onChange={(e) => setFlatModel(e.target.value)} className={selectCls()}>
                  <option value="">Use block default</option>
                  {meta.flat_models.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </Field>
              <Field label="Lease start year" htmlFor="lease" optional hint="Defaults to the block's recorded lease." error={fieldErr('lease_commence_year')}>
                <input id="lease" type="number" value={lease} onChange={(e) => setLease(e.target.value)} placeholder="e.g. 1985" className={selectCls(fieldErr('lease_commence_year'))} />
              </Field>
            </div>
          )}
        </div>
      </fieldset>

      {serverError && !serverError.field && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800">{serverError.message}</div>
      )}

      <button type="submit" disabled={loading || !!unsupported}
        className="w-full rounded-lg bg-brand-600 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60">
        {loading ? 'Estimating…' : 'Get estimate'}
      </button>
    </form>
  )
}
