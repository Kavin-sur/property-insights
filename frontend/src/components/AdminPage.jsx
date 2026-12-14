import { useEffect, useState } from 'react'
import { adminOverview, adminUsers, adminUpdateUser, adminModels, adminActivateModel, dateLabel } from '../api'

const TABS = [['overview', 'Overview'], ['users', 'Accounts'], ['models', 'Models']]
const when = (iso) => (iso ? new Date(iso).toLocaleString('en-SG', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—')

function Overview() {
  const [o, setO] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { adminOverview().then(setO).catch((e) => setErr(e.message)) }, [])
  if (err) return <p className="err" role="alert">{err}</p>
  if (!o) return <p><span className="loading" /> Loading</p>
  const tiles = [
    ['Accounts', o.accounts.users], ['Premium', o.accounts.premium], ['Admins', o.accounts.admins],
    ['Saved predictions', o.predictions.saved], ['Demo payments', o.accounts.payments],
  ]
  return (
    <>
      <div className="tiles">{tiles.map(([k, v]) => <div key={k}><b>{v.toLocaleString()}</b><span>{k}</span></div>)}</div>
      <div className="adm-grid">
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--sun)', outline: '1.5px solid #000' }} />Data in use</h2>
          <table className="tbl"><tbody>
            <tr><td>HDB resale sales</td><td className="r">{o.data.transactions.toLocaleString()}</td></tr>
            <tr><td>Period</td><td className="r">{o.data.period}</td></tr>
            <tr><td>Towns, blocks</td><td className="r">{o.data.towns}, {o.data.blocks.toLocaleString()}</td></tr>
            <tr><td>Market level of predictions</td><td className="r">{o.data.market_level.label}</td></tr>
          </tbody></table>
        </section>
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--blue)' }} />Published models and scenarios</h2>
          <table className="tbl"><tbody>
            <tr><td>Valuation model</td><td className="r">{o.models.valuation}</td></tr>
            <tr><td>Market outlook model</td><td className="r">{o.models.market_outlook}</td></tr>
            <tr><td>Scenario set</td><td className="r">{o.scenario_version}</td></tr>
            <tr><td>Scenarios</td><td className="r">{o.scenarios.map((s) => s.name).join(', ')}</td></tr>
          </tbody></table>
        </section>
      </div>
      <h2 className="sec" style={{ marginTop: 30 }}><i className="dot" style={{ background: 'var(--coral)' }} />Recent admin actions</h2>
      {o.audit.length === 0 ? <p className="muted">No admin changes yet.</p> : (
        <table className="tbl">
          <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
          <tbody>{o.audit.map((a, i) => <tr key={i}><td>{when(a.created_at)}</td><td>{a.admin}</td><td>{a.action.replace('_', ' ')}</td><td>{a.target}</td><td>{a.detail}</td></tr>)}</tbody>
        </table>
      )}
    </>
  )
}

function Users({ me, onChanged }) {
  const [users, setUsers] = useState(null)
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const [q, setQ] = useState('')
  useEffect(() => { adminUsers().then(setUsers).catch((e) => setErr(e.message)) }, [])

  const change = async (u, changes) => {
    setErr(null); setMsg(null)
    try {
      const nu = await adminUpdateUser(u.user_id, changes)
      setUsers((xs) => xs.map((x) => (x.user_id === u.user_id ? { ...x, ...nu } : x)))
      setMsg(`Updated ${u.email}.`)
      if (u.user_id === me.user_id) onChanged(nu)
    } catch (e) {
      setErr(e.message)
    }
  }
  if (!users) return err ? <p className="err" role="alert">{err}</p> : <p><span className="loading" /> Loading</p>
  const shown = users.filter((u) => !q || (u.name + ' ' + u.email).toLowerCase().includes(q.toLowerCase()))
  return (
    <>
      <div className="field" style={{ maxWidth: 420 }}>
        <label htmlFor="u-q">Find an account</label>
        <input id="u-q" className="inp" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or email" />
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {msg && <p className="okmsg" role="status">{msg}</p>}
      <div className="tbl-scroll">
        <table className="tbl users">
          <thead><tr><th>Account</th><th>Role</th><th>Plan</th><th>Status</th><th className="r">Saved</th><th>Joined</th><th>Last login</th></tr></thead>
          <tbody>
            {shown.map((u) => {
              const self = u.user_id === me.user_id
              return (
                <tr key={u.user_id} className={u.status === 'disabled' ? 'off' : undefined}>
                  <td><b>{u.name}</b>{self && ' (you)'}<span className="fine" style={{ display: 'block' }}>{u.email}</span></td>
                  <td>
                    <select className="mini" value={u.role} disabled={self} aria-label={`Role for ${u.email}`} onChange={(e) => change(u, { role: e.target.value })}>
                      <option value="user">User</option><option value="admin">Admin</option>
                    </select>
                  </td>
                  <td>
                    <select className="mini" value={u.plan} aria-label={`Plan for ${u.email}`} onChange={(e) => change(u, { plan: e.target.value })}>
                      <option value="free">Free</option><option value="premium">Premium</option>
                    </select>
                    {u.plan_ends_at && <span className="fine" style={{ display: 'block' }}>ends {dateLabel(u.plan_ends_at)}</span>}
                  </td>
                  <td>
                    <select className="mini" value={u.status} disabled={self} aria-label={`Status for ${u.email}`} onChange={(e) => change(u, { status: e.target.value })}>
                      <option value="active">Active</option><option value="disabled">Disabled</option>
                    </select>
                  </td>
                  <td className="r">{u.saved}</td>
                  <td>{dateLabel(u.created_at)}</td>
                  <td>{when(u.last_login_at)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="fine">Disabling an account signs it out everywhere. You cannot change your own role or status, so there is always an admin.</p>
    </>
  )
}

function Models() {
  const [models, setModels] = useState(null)
  const [err, setErr] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { adminModels().then(setModels).catch((e) => setErr(e.message)) }, [])
  const publish = async (id) => {
    setBusy(true); setErr(null)
    try { setModels((await adminActivateModel(id)).models); setConfirm(null) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  if (!models) return err ? <p className="err" role="alert">{err}</p> : <p><span className="loading" /> Loading</p>
  const group = (task) => models.filter((m) => m.task === task)
  const metric = (m) => (m.task === 'valuation'
    ? `${m.metrics.mape_pct}% typical error on ${m.metrics.test_sales.toLocaleString()} test sales, range held ${m.metrics.interval_coverage_pct}%`
    : ['1', '3', '5', '10'].filter((y) => m.metrics[`mae_${y}y_pct`] != null).map((y) => `${y}y ${m.metrics[`mae_${y}y_pct`]}%`).join(', ') + ' back-tested error')
  return (
    <>
      {err && <p className="err" role="alert">{err}</p>}
      {[['valuation', 'Valuation model (today’s price)'], ['market_outlook', 'Market outlook model (future prices)']].map(([task, title]) => (
        <section key={task} style={{ marginBottom: 34 }}>
          <h2 className="sec"><i className="dot" style={{ background: task === 'valuation' ? 'var(--sun)' : 'var(--coral)', outline: task === 'valuation' ? '1.5px solid #000' : undefined }} />{title}</h2>
          <table className="tbl">
            <thead><tr><th>Version</th><th>Trained</th><th>Data</th><th>Tested accuracy</th><th className="r">Status</th></tr></thead>
            <tbody>
              {group(task).map((m) => (
                <tr key={m.model_id}>
                  <td><b>{m.model_id}</b><span className="fine" style={{ display: 'block' }}>{m.algorithm}</span></td>
                  <td>{when(m.trained_at)}</td>
                  <td>{m.data}</td>
                  <td>{metric(m)}</td>
                  <td className="r">
                    {m.active ? <span className="badge b-prem">Published</span> : confirm === m.model_id ? (
                      <span className="confirm"><button className="pill sm line" onClick={() => setConfirm(null)}>Keep current</button>
                        <button className="pill sm dark" disabled={busy} onClick={() => publish(m.model_id)}>{busy && <span className="loading" />}Publish</button></span>
                    ) : <button className="pill sm line" onClick={() => setConfirm(m.model_id)}>Publish this version</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
      <p className="fine">Publishing switches new predictions to that version straight away and is recorded in the admin log. Saved predictions keep the version they were made with. New versions come from the training pipeline (pipeline/train.py and pipeline/train_outlook.py).</p>
    </>
  )
}

export default function AdminPage({ user, onChanged }) {
  const [tab, setTab] = useState('overview')
  if (!user || user.role !== 'admin') {
    return (
      <div className="fo">
        <div className="fo-head"><h1 className="serif d2">Admin</h1></div>
        <div className="gate"><p className="serif" style={{ margin: 0 }}>Only admin accounts can open this page.</p>{!user && <a className="pill dark" href="#/account">Log in</a>}</div>
      </div>
    )
  }
  return (
    <div className="fo">
      <div className="fo-head">
        <div><p className="crumb">Signed in as {user.email}</p><h1 className="serif d2">Admin</h1></div>
        <div className="seg" role="tablist" aria-label="Admin sections">
          {TABS.map(([id, label]) => <button key={id} role="tab" aria-selected={tab === id} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>)}
        </div>
      </div>
      {tab === 'overview' && <Overview />}
      {tab === 'users' && <Users me={user} onChanged={onChanged} />}
      {tab === 'models' && <Models />}
    </div>
  )
}
