import { useEffect, useState } from 'react'
import { listSaved, deleteSaved, relabelSaved, sgd, titleCase, flatLabel, storeyLabel, dateLabel } from '../api'
import { LockIcon } from './ui'

const MAX_COMPARE = 3

export default function SavedPage({ user, onOpen, onCompare, onUpgrade }) {
  const [items, setItems] = useState(null)
  const [err, setErr] = useState(null)
  const [picked, setPicked] = useState([])
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(null)
  const [editing, setEditing] = useState(null) // { id, text }

  useEffect(() => {
    if (!user) return
    listSaved().then(setItems).catch((e) => setErr(e.message))
  }, [user])

  if (!user) {
    return (
      <div className="fo">
        <div className="fo-head"><h1 className="serif d2">Saved predictions</h1></div>
        <div className="gate">
          <p className="serif" style={{ margin: 0 }}>Log in to see your saved predictions, or create a free account to start saving.</p>
          <div className="acts" style={{ marginTop: 0 }}>
            <a className="pill dark" href="#/account">Log in</a>
            <a className="pill line" href="#/account/new">Create account</a>
          </div>
        </div>
      </div>
    )
  }

  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_COMPARE ? [...p, id] : p))
  const remove = async (id) => {
    setBusy(id)
    try {
      await deleteSaved(id)
      setItems((xs) => xs.filter((x) => x.prediction_id !== id))
      setPicked((p) => p.filter((x) => x !== id))
      setConfirm(null)
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(null)
    }
  }

  const saveLabel = async (e) => {
    e.preventDefault()
    const { id, text } = editing
    try {
      const r = await relabelSaved(id, text.trim() || null)
      setItems((xs) => xs.map((x) => (x.prediction_id === id ? { ...x, label: r.label } : x)))
      setEditing(null)
    } catch (ex) {
      setErr(ex.message)
    }
  }

  return (
    <div className="fo">
      <div className="fo-head">
        <div>
          <p className="crumb">{user.name}</p>
          <h1 className="serif d2">Saved predictions</h1>
        </div>
        <div className="acts" style={{ marginTop: 0 }}>
          <button className="pill dark" disabled={picked.length < 2} onClick={() => (user.premium ? onCompare(picked) : onUpgrade())}
            title={picked.length < 2 ? 'Tick two or three predictions to compare them' : undefined}>
            Compare selected ({picked.length}){!user.premium && <> <span className="lock"><LockIcon /> Premium</span></>}
          </button>
          <a className="pill line" href="#/predict">New prediction</a>
        </div>
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {items === null && !err && <p><span className="loading" /> Loading</p>}
      {items?.length === 0 && (
        <div className="gate">
          <p className="serif" style={{ margin: 0 }}>Nothing saved yet. Predict a flat, then select Save prediction on the result.</p>
          <a className="pill dark" href="#/predict">Predict a flat</a>
        </div>
      )}
      {items?.length > 0 && (
        <>
          <p className="muted" style={{ marginTop: 0 }}>Each saved prediction keeps the figures, model and scenario from the day it was made. Add a label to tell them apart, and tick up to {MAX_COMPARE} to compare.</p>
          <ul className="saved">
            {items.map((x) => {
              const on = picked.includes(x.prediction_id)
              return (
                <li key={x.prediction_id} className={on ? 'on' : undefined}>
                  <label className="sv-pick">
                    <input type="checkbox" checked={on} onChange={() => toggle(x.prediction_id)} disabled={!on && picked.length >= MAX_COMPARE}
                      aria-label={`Select ${titleCase(x.address)} to compare`} />
                  </label>
                  <div className="sv-main">
                    {editing?.id === x.prediction_id ? (
                      <form className="sv-label" onSubmit={saveLabel}>
                        <input className="mini" value={editing.text} maxLength={80} autoFocus aria-label="Label"
                          placeholder="e.g. Parents’ flat" onChange={(e) => setEditing({ ...editing, text: e.target.value })} />
                        <button className="pill sm dark">Save label</button>
                        <button type="button" className="pill sm line" onClick={() => setEditing(null)}>Cancel</button>
                      </form>
                    ) : x.label ? <b>{x.label}</b> : null}
                    <b className={x.label ? 'sv-sub' : undefined}>{titleCase(x.address)}{x.postal_code ? `, ${x.postal_code}` : ''}</b>
                    <span>{flatLabel(x.flat_type)}, {x.floor_area_sqm} sqm, storey {storeyLabel(x.storey_range)}, {titleCase(x.town || '')}</span>
                    <span className="fine">Saved {dateLabel(x.saved_at)}{x.scenario_name ? `, with the ${x.scenario_name.toLowerCase()} scenario` : ''}</span>
                  </div>
                  <div className="sv-num"><span className="small">Today</span><b>{sgd(x.estimated_price)}</b></div>
                  <div className="sv-num"><span className="small">In {x.five_year_price ? 5 : 3} years</span><b className="blue">{x.five_year_price ? sgd(x.five_year_price) : x.three_year_price ? sgd(x.three_year_price) : 'S$—'}</b></div>
                  <div className="sv-act">
                    {confirm === x.prediction_id ? (
                      <span className="confirm" role="group" aria-label="Confirm delete">
                        <span className="small">Remove from saved?</span>
                        <button className="pill sm line" onClick={() => setConfirm(null)}>Keep it</button>
                        <button className="pill sm danger" disabled={busy === x.prediction_id} onClick={() => remove(x.prediction_id)}>Remove</button>
                      </span>
                    ) : (
                      <>
                        <button className="pill sm dark" onClick={() => onOpen(x.prediction_id)}>Open</button>
                        <button className="pill sm line" onClick={() => setEditing({ id: x.prediction_id, text: x.label || '' })}
                          aria-label={`Label ${titleCase(x.address)}`}>Label</button>
                        <button className="pill sm line" onClick={() => setConfirm(x.prediction_id)} aria-label={`Remove ${titleCase(x.address)} from saved`}>Remove</button>
                      </>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}
