import { useEffect, useState } from 'react'
import AddressInput from './AddressInput'
import ExtraDetails from './ExtraDetails'
import { detailsPayload, missingYears } from '../detailAnswers'
import { HdbArt } from './ui'
import { site, listOf, getBlock, titleCase, flatLabel, storeyLabel } from '../api'


// Pick valid values for a block: keeps the user's choice when the block allows it, otherwise the block's most common option.
function fitToBlock(block, prev) {
  const types = Object.keys(block.flat_types)
  const flatType = types.includes(prev.flat_type) ? prev.flat_type
    : types.reduce((a, b) => (block.flat_types[b].sales > block.flat_types[a].sales ? b : a), types[0])
  const ft = block.flat_types[flatType]
  const area = prev.floor_area_sqm && prev.flat_type === flatType && prev.floor_area_sqm >= ft.min_area && prev.floor_area_sqm <= ft.max_area
    ? prev.floor_area_sqm : ft.typical_area
  const storey = block.storey_ranges.includes(prev.storey_range) ? prev.storey_range
    : block.storey_ranges[Math.floor((block.storey_ranges.length - 1) / 2)]
  const model = ft.models.includes(prev.flat_model) ? prev.flat_model : ft.flat_model
  return { flat_type: flatType, floor_area_sqm: area, storey_range: storey, flat_model: model }
}

export default function PredictForm({ meta, initial, prefill, busy, error, onSubmit, openDetails = false, plan = 'free', kept = null }) {
  const [text, setText] = useState(initial?.addressText || '')
  const [block, setBlock] = useState(initial?.block || null)
  const [blockErr, setBlockErr] = useState(null)
  const [loadingBlock, setLoadingBlock] = useState(false)
  const [v, setV] = useState(initial?.values || {})
  const [areaText, setAreaText] = useState(initial?.values?.floor_area_sqm ? String(initial.values.floor_area_sqm) : '')
  const [answers, setAnswers] = useState(initial?.answers || {})
  const [xdOpen, setXdOpen] = useState(openDetails || Object.keys(initial?.answers || {}).length > 0)
  const [cats, setCats] = useState([])

  const pickAddress = (hit) => {
    setText(hit.postal_code ? `${titleCase(hit.address)}` : hit.address)
    setBlockErr(null); setLoadingBlock(true)
    getBlock(hit.address)
      .then((b) => {
        setBlock(b); setText(titleCase(b.address))
        const next = fitToBlock(b, v)
        setV(next); setAreaText(String(next.floor_area_sqm))
      })
      .catch((e) => { setBlock(null); setBlockErr(e.message) })
      .finally(() => setLoadingBlock(false))
  }

  // An address typed on the home page arrives here once, as if it had been picked from the suggestions
  useEffect(() => { if (prefill) pickAddress({ address: prefill }) }, [prefill]) // eslint-disable-line react-hooks/exhaustive-deps

  // Typing a new address clears the block, so stale limits never apply.
  const onType = (t) => { setText(t); if (block && t !== titleCase(block.address)) setBlock(null) }

  const ft = block && v.flat_type ? block.flat_types[v.flat_type] : null
  const setType = (t) => {
    const f = block.flat_types[t]
    const models = f.models.includes(v.flat_model) ? v.flat_model : f.flat_model
    setV({ ...v, flat_type: t, floor_area_sqm: f.typical_area, flat_model: models }); setAreaText(String(f.typical_area))
  }
  const area = parseFloat(areaText)
  const areaBad = ft && (!(area > 0) || area < ft.min_area || area > ft.max_area)

  // keep the typed text as it is, and update the value sent to the server only when it is a valid area
  const changeArea = (text) => {
    setAreaText(text)
    const n = parseFloat(text)
    if (ft && n >= ft.min_area && n <= ft.max_area) setV((s) => ({ ...s, floor_area_sqm: n }))
  }

  const noYear = missingYears(cats, answers)
  const ready = block && v.flat_type && v.storey_range && !areaBad && !busy && !noYear.length
  const submit = (e) => {
    e.preventDefault()
    if (!ready) return
    onSubmit({
      payload: { property_type: 'hdb', address: block.address, flat_type: v.flat_type, floor_area_sqm: v.floor_area_sqm, storey_range: v.storey_range, flat_model: v.flat_model, details: detailsPayload(cats, answers) },
      form: { addressText: text, block, values: v, answers },
    })
  }

  const open = plan === 'premium' ? site.horizons : site.free_horizons // years ahead on this plan
  const startAgain = () => { setText(''); setBlock(null); setBlockErr(null); setV({}); setAreaText(''); setAnswers({}); document.getElementById('address')?.focus() }

  const fieldErr = (f) => (error && error.field === f ? error.message : null)
  const generalErr = error && !['address', 'flat_type', 'floor_area_sqm', 'storey_range', 'flat_model', 'details'].includes(error.field) ? error.message : null
  const hidden = block ? meta.storey_ranges.filter((r) => !block.storey_ranges.includes(r)) : []

  return (
    <div className="wf01">
      <form className="col-form" onSubmit={submit} noValidate>
        {kept ? <h1 className="serif d1">Edit {kept.name}</h1> : <h1 className="serif d1">What will your flat<br />be worth?</h1>}
        <p className="lead">{kept ? 'Update what has changed and get a new estimate. Earlier results stay as they are.' : <>Today’s price and a prediction for {listOf(open)} years ahead, based on the flat itself and Singapore’s economy.</>}</p>

        {!kept && (
        <div className="field" style={{ marginTop: 40 }}>
          <span className="lab" id="pt-lab">Property type</span>
          <div className="seg" role="group" aria-labelledby="pt-lab">
            <button type="button" aria-pressed="true">HDB flat</button>
            <button type="button" disabled title={meta.unsupported_property_types.condo}>Condominium</button>
            <button type="button" disabled title={meta.unsupported_property_types.landed}>Landed</button>
          </div>
          <p className="help">Condominium and landed homes need private transaction data, so they are not available yet.</p>
        </div>
        )}

        <div className="field" style={kept ? { marginTop: 40 } : undefined}>
          {kept ? <span className="lab">Address</span> : <label htmlFor="address">Address or postal code</label>}
          {kept ? <p className="kept-addr">{text || titleCase(prefill)}</p> : <AddressInput value={text} onChange={onType} onSelect={pickAddress} error={blockErr || fieldErr('address')} />}
          {loadingBlock && <p className="help"><span className="loading" /> Looking up the block</p>}
          {(blockErr || fieldErr('address')) && <p className="help bad" role="alert">{blockErr || fieldErr('address')}</p>}
          {block && !loadingBlock && (
            <p className="found"><span className="okdot" /><b>Postal code {block.postal_code || 'not on record'}</b>
              <span className="muted">{titleCase(block.town)}, lease from {block.lease_commence_year}, {block.highest_floor_recorded} storeys recorded, {block.dist_mrt_km} km to {block.nearest_mrt.replace(' MRT Station', '')} MRT</span></p>
          )}
          {block && !loadingBlock && block.upcoming_mrt?.length > 0 && (
            <p className="found"><span className="okdot" style={{ background: 'var(--iris)' }} /><b>Coming soon</b>
              <span className="muted">{block.upcoming_mrt.slice(0, 2).map((u) => `${u.name} (${u.line}) opens ${u.opens}, ${u.dist_km.toFixed(2)} km`).join('; ')}</span></p>
          )}
        </div>

        <fieldset className="field" disabled={!block} style={{ border: 0, padding: 0, margin: '0 0 22px', opacity: block ? 1 : .45 }}>
          <legend className="lab" style={{ padding: 0 }}>Flat type</legend>
          <div className="chips">
            {meta.flat_types.map((t) => {
              const has = block && block.flat_types[t]
              return (
                <button key={t} type="button" className="chip" aria-pressed={v.flat_type === t && !!has} disabled={!has}
                  title={block && !has ? `No ${flatLabel(t)} flats in this block` : undefined} onClick={() => setType(t)}>
                  {flatLabel(t)}
                </button>
              )
            })}
          </div>
          {block && <p className="help">This block has {Object.keys(block.flat_types).map(flatLabel).join(' and ')} flats. Other types are turned off.</p>}
          {fieldErr('flat_type') && <p className="help bad">{fieldErr('flat_type')}</p>}
        </fieldset>

        <div className="row3" style={{ opacity: block ? 1 : .45 }}>
          <div className="field">
            <label htmlFor="area">Floor area</label>
            <div className="unitwrap">
              <input id="area" className="inp" inputMode="decimal" disabled={!ft} aria-invalid={!!areaBad || !!fieldErr('floor_area_sqm')}
                value={areaText} onChange={(e) => changeArea(e.target.value.replace(/[^\d.]/g, ''))} />
              <span className="unit">sqm</span>
            </div>
            {ft && <input type="range" className="range" aria-label="Floor area slider" min={ft.min_area} max={ft.max_area} step="1"
              value={Math.min(Math.max(area || ft.typical_area, ft.min_area), ft.max_area)} onChange={(e) => changeArea(e.target.value)} />}
            {ft && <p className={`help ${areaBad ? 'bad' : ''}`}>{areaBad ? `Enter ${ft.min_area} to ${ft.max_area} sqm for a ${flatLabel(v.flat_type)} flat in this block.` : `Recorded here: ${ft.recorded_min_area}–${ft.recorded_max_area} sqm`}</p>}
            {fieldErr('floor_area_sqm') && <p className="help bad">{fieldErr('floor_area_sqm')}</p>}
          </div>
          <div className="field">
            <label htmlFor="storey">Storey</label>
            <select id="storey" className="inp" disabled={!block} value={v.storey_range || ''} onChange={(e) => setV({ ...v, storey_range: e.target.value })}>
              {(block ? block.storey_ranges : []).map((r) => <option key={r} value={r}>{storeyLabel(r)}</option>)}
            </select>
            {block && <p className="help">{hidden.length ? `Up to storey ${block.highest_floor_recorded}, the highest recorded in this block.` : 'All storey ranges are available.'}</p>}
            {fieldErr('storey_range') && <p className="help bad">{fieldErr('storey_range')}</p>}
          </div>
          <div className="field">
            <label htmlFor="model">Flat model</label>
            <select id="model" className="inp" disabled={!ft} value={v.flat_model || ''} onChange={(e) => setV({ ...v, flat_model: e.target.value })}>
              {(ft ? ft.models : []).map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
            {ft && <p className="help">{ft.models.length === 1 ? 'The only model recorded for this type.' : `${ft.models.length} models recorded for this type.`}</p>}
          </div>
        </div>

        {block && <p className="muted" style={{ margin: '-6px 0 22px' }}>Remaining lease: <b style={{ color: '#000', fontWeight: 500 }}>about {Math.floor(block.remaining_lease_years)} years</b> (99-year lease from {block.lease_commence_year}). Taken from HDB records.</p>}
        <ExtraDetails answers={answers} setAnswers={setAnswers} open={xdOpen} setOpen={setXdOpen} block={block} onCats={setCats} />
        {fieldErr('details') && <p className="err" role="alert" style={{ marginBottom: 18 }}>{fieldErr('details')}</p>}
        {noYear.length > 0 && <p className="help bad" style={{ margin: '-8px 0 18px' }}>Choose the year done for: {noYear.join(', ')}.</p>}
        {generalErr && <p className="err" role="alert" style={{ marginBottom: 18 }}>{generalErr}</p>}

        <div className="cta-row">
          <button className="pill primary lg" type="submit" disabled={!ready}>
            {busy ? <><span className="loading" /> Predicting</> : kept ? 'Save and predict' : 'Predict the price'}
          </button>
          {kept ? <button type="button" className="pill line lg" onClick={kept.onCancel}>Cancel</button> : block && <button type="button" className="pill line lg" onClick={startAgain}>Clear the form</button>}
          <span className="muted">{!block ? 'Start with the address. The other fields follow the block.' : `${plan === 'premium' ? 'Today’s' : 'Free plan: today’s'} price plus ${listOf(open)} years.`}</span>
        </div>
      </form>

      <aside className="panel-sun" aria-label="About this block">
        <HdbArt />
        {block ? (
          <>
            <p className="serif statement">Block {block.address.split(' ')[0]} {titleCase(block.address.split(' ').slice(1).join(' '))} has {block.sales_recorded} resales on record since {site.model.data_period.start.slice(0, 4)}.</p>
            <div className="facts">
              <div><b>{block.highest_floor_recorded}</b><span>highest storey recorded, so storeys above it are hidden</span></div>
              <div><b>{Math.floor(block.remaining_lease_years)} yrs</b><span>left on the lease today, and it falls by a year every year</span></div>
            </div>
          </>
        ) : (
          <>
            <p className="serif statement">Prices move with the economy. We show how far, and how unsure that is.</p>
            <div className="facts">
              <div><b>{open.length}</b><span>prediction years on your plan: {listOf(open)}{plan !== 'premium' && ` (${listOf(site.premium_horizons)} with Premium)`}</span></div>
              <div><b>6</b><span>economic drivers, including GDP, interest rates and cooling measures</span></div>
            </div>
          </>
        )}
      </aside>
    </div>
  )
}
