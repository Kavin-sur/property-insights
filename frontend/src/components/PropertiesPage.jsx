import { useEffect, useState } from 'react'
import { listProperties, sgd, titleCase, flatLabel, storeyLabel, dateLabel } from '../api'
import { LockIcon } from './ui'


// The furthest free or Premium year a result has, for the list.
const last = (x) => Object.entries(x.future).sort((a, b) => b[0] - a[0])[0]

export default function PropertiesPage({ user, onCompare, onUpgrade }) {
  const [items, setItems] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { listProperties().then(setItems).catch((e) => setErr(e.message)) }, [])
  const comparable = (items || []).filter((x) => x.latest)

  const group = (purpose, title) => {
    const xs = (items || []).filter((x) => x.purpose === purpose)
    if (!xs.length) return null
    return (
      <section style={{ marginTop: 34 }}>
        <h2 className="sec"><i className="dot" style={{ background: purpose === 'own' ? 'var(--mint)' : 'var(--coral)' }} />{title}</h2>
        <ul className="saved props">
          {xs.map((x) => {
            const l = x.latest
            const [y, h] = l ? last(l) : []
            return (
              <li key={x.property_id}>
                <div className="sv-main">
                  <a className="pp-name" href={`#/properties/${x.property_id}`}>{x.name}</a>
                  <span>{l ? `${titleCase(l.address)}, ${flatLabel(l.flat_type)}, ${l.floor_area_sqm} sqm, storey ${storeyLabel(l.storey_range)}` : titleCase(x.inputs.address)}</span>
                  <span className="fine">{l ? `Last predicted ${dateLabel(l.created_at)}` : 'Not predicted yet'}{x.results > 1 ? `, ${x.results} results` : ''}</span>
                </div>
                <div className="sv-num"><span className="small">Today</span><b>{l ? sgd(l.estimated_price) : 'S$—'}</b></div>
                <div className="sv-num">
                  {purpose === 'considering' && x.asking_price
                    ? <><span className="small">Asking</span><b>{sgd(x.asking_price)}</b></>
                    : <><span className="small">{h ? `In ${y} years` : 'Later'}</span><b className="blue">{h ? sgd(h.predicted_price) : 'S$—'}</b></>}
                </div>
                <div className="sv-act"><a className="pill sm dark" href={`#/properties/${x.property_id}`}>{purpose === 'considering' && !x.asking_price ? 'Check an offer' : 'Open'}</a></div>
              </li>
            )
          })}
        </ul>
      </section>
    )
  }

  return (
    <div className="fo">
      <div className="fo-head">
        <div>
          <p className="crumb">{user.name}</p>
          <h1 className="serif d2">My properties</h1>
        </div>
        <div className="acts" style={{ marginTop: 0 }}>
          {comparable.length > 1 && (
            <button className="pill line" onClick={() => (user.premium ? onCompare(comparable.slice(0, 3).map((x) => x.latest.prediction_id)) : onUpgrade())}>
              Compare{!user.premium && <> <span className="lock"><LockIcon /> Premium</span></>}
            </button>
          )}
          <a className="pill dark" href="#/predict">Add a flat</a>
        </div>
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {items === null && !err && <p><span className="loading" /> Loading</p>}
      {items?.length === 0 && (
        <div className="gate">
          <p className="serif" style={{ margin: 0, maxWidth: 640 }}>Keep your own flat here, or one you may buy. Predict it first, then select Add to My properties.</p>
          <a className="pill dark" href="#/predict">Predict a flat</a>
        </div>
      )}
      {group('own', 'Flats you own')}
      {group('considering', 'Flats you are considering')}
    </div>
  )
}
