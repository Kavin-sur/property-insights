import { useEffect, useState } from 'react'
import { site,
  adminOverview, adminUsers, adminUpdateUser, adminCategories, adminAddCategory, adminEditCategory, adminCategoryStatus,
  adminUpdates, dateLabel, townLabel, CHOICE_LABELS,
} from '../api'

const TABS = [['overview', 'Overview'], ['users', 'Users'], ['categories', 'Property categories'], ['updates', 'Automatic updates']]
const when = (iso) => (iso ? new Date(iso).toLocaleString('en-SG', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—')
const Loading = () => <p><span className="loading" /> Loading</p>
const ACTIONS = {
  update_user: 'Changed user',
  add_category: 'Added category', edit_category: 'Edited category', retire_category: 'Retired category', restore_category: 'Restored category',
}

// Counts of one profile answer across all users, as a simple bar list.
function Spread({ title, counts, labels }) {
  const rows = Object.entries(counts || {}).sort((a, b) => b[1] - a[1])
  const max = Math.max(1, ...rows.map((r) => r[1]))
  return (
    <section className="spread">
      <h3 className="lab">{title}</h3>
      {rows.length === 0 ? <p className="small muted">No answers yet.</p> : (
        <ul>{rows.map(([k, n]) => (
          <li key={k}><span>{labels ? labels[k] || k : k}</span><i style={{ width: `${(n / max) * 100}%` }} aria-hidden="true" /><b>{n}</b></li>
        ))}</ul>
      )}
    </section>
  )
}

function Overview() {
  const [o, setO] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { adminOverview().then(setO).catch((e) => setErr(e.message)) }, [])
  if (err) return <p className="err" role="alert">{err}</p>
  if (!o) return <Loading />
  const a = o.analytics
  const tiles = [
    ['Accounts', o.accounts.users], ['Premium', o.accounts.premium], ['New in 30 days', a.signups_30d], ['Active in 30 days', a.logins_30d],
    ['Predictions', o.predictions.predictions], ['With extra details', o.predictions.with_details], ['Saved', o.predictions.saved],
  ]
  const v = o.models.valuation, m = o.models.market_outlook
  return (
    <>
      <div className="tiles">{tiles.map(([k, n]) => <div key={k}><b>{n.toLocaleString()}</b><span>{k}</span></div>)}</div>

      <h2 className="sec" style={{ marginTop: 30 }}><i className="dot" style={{ background: 'var(--lilac)' }} />Who uses the site</h2>
      <p className="muted" style={{ marginTop: 0 }}>Totals of profile answers. Individual answers are not shown here.</p>
      <div className="spreads">
        <Spread title="Goal" counts={a.intent} labels={CHOICE_LABELS.intent} />
        <Spread title="Age range" counts={a.age_range} />
        <Spread title="Marital status" counts={a.marital_status} labels={CHOICE_LABELS.marital_status} />
        <Spread title="Gender" counts={a.gender} labels={CHOICE_LABELS.gender} />
        <Spread title="Most followed towns" counts={Object.fromEntries(a.top_towns.map(([t, n]) => [townLabel(t), n]))} />
      </div>

      <div className="adm-grid" style={{ marginTop: 30 }}>
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--sun)', outline: '1.5px solid #000' }} />Data and models in use</h2>
          <table className="tbl"><tbody>
            <tr><td>HDB resale sales</td><td className="r">{o.data.transactions.toLocaleString()} ({o.data.period})</td></tr>
            <tr><td>Towns, blocks</td><td className="r">{o.data.towns}, {o.data.blocks.toLocaleString()}</td></tr>
            <tr><td>Valuation model</td><td className="r">{v.model_id}<span className="fine" style={{ display: 'block' }}>{v.mape_pct}% typical error, tested on {v.test_period}</span></td></tr>
            <tr><td>Market outlook model</td><td className="r">{m.model_id}<span className="fine" style={{ display: 'block' }}>data {m.data}; 1-year back-test error {m.backtest_1y_pct}%</span></td></tr>
            <tr><td>Market level of predictions</td><td className="r">{o.models.market_level}</td></tr>
          </tbody></table>
        </section>
        <section>
          <h2 className="sec"><i className="dot" style={{ background: 'var(--blue)' }} />Automatic updates</h2>
          <table className="tbl"><tbody>
            <tr><td>Schedule</td><td className="r">{o.updates.schedule}{!o.updates.enabled && <span className="fine" style={{ display: 'block' }}>Switched off on this server</span>}</td></tr>
            <tr><td>Next run</td><td className="r">{o.updates.enabled ? when(o.updates.next_run) : '—'}</td></tr>
            <tr><td>Last run</td><td className="r">{o.updates.last_run ? `${when(o.updates.last_run.started_at)}, ${o.updates.last_run.status.replace('_', ' ')}` : 'None yet'}</td></tr>
            <tr><td>Property categories in use</td><td className="r">{o.categories} <a href="#/admin/categories">Manage</a></td></tr>
          </tbody></table>
        </section>
      </div>

      <h2 className="sec" style={{ marginTop: 30 }}><i className="dot" style={{ background: 'var(--coral)' }} />Recent admin actions</h2>
      {o.audit.length === 0 ? <p className="muted">No admin changes yet.</p> : (
        <div className="tbl-scroll"><table className="tbl">
          <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
          <tbody>{o.audit.map((x, i) => <tr key={i}><td>{when(x.created_at)}</td><td>{x.admin}</td><td>{ACTIONS[x.action] || x.action.replace(/_/g, ' ')}</td><td>{x.target}</td><td>{x.detail}</td></tr>)}</tbody>
        </table></div>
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
  const [ask, setAsk] = useState(null) // a change of access waiting to be confirmed
  const change = async (u, changes) => {
    setErr(null); setMsg(null); setAsk(null)
    try {
      const nu = await adminUpdateUser(u.user_id, changes)
      setUsers((xs) => xs.map((x) => (x.user_id === u.user_id ? { ...x, ...nu } : x)))
      setMsg(`Updated ${u.email}.`)
      if (u.user_id === me.user_id) onChanged(nu)
    } catch (e) {
      setErr(e.message)
    }
  }
  if (!users) return err ? <p className="err" role="alert">{err}</p> : <Loading />
  const shown = users.filter((u) => !q || `${u.name} ${u.email}`.toLowerCase().includes(q.toLowerCase()))
  return (
    <>
      <div className="field" style={{ maxWidth: 420 }}>
        <label htmlFor="u-q">Find a user</label>
        <input id="u-q" className="inp" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or email" />
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {msg && <p className="okmsg" role="status">{msg}</p>}
      {ask && (
        <div className="confirm-box" role="alertdialog" aria-label="Confirm the change" style={{ marginBottom: 18 }}>
          <p style={{ marginTop: 0 }}>{ask.text}</p>
          <div className="acts" style={{ marginTop: 0 }}>
            <button className="pill line" onClick={() => setAsk(null)} autoFocus>Keep as it is</button>
            <button className={`pill ${ask.danger ? 'danger' : 'dark'}`} onClick={() => change(ask.u, ask.changes)}>{ask.yes}</button>
          </div>
        </div>
      )}
      {shown.length === 0 && <p className="muted">No user matches “{q}”.</p>}
      <div className="tbl-scroll">
        <table className="tbl users">
          <thead><tr><th>User</th><th>Role</th><th>Plan</th><th>Status</th><th>Goal</th><th className="r">Saved</th><th>Joined</th><th>Last login</th></tr></thead>
          <tbody>
            {shown.map((u) => {
              const self = u.user_id === me.user_id
              return (
                <tr key={u.user_id} className={u.status === 'disabled' ? 'off' : undefined}>
                  <td><b>{u.name}</b>{self && ' (you)'}<span className="fine" style={{ display: 'block' }}>{u.email}{u.email_verified && ', verified'}</span></td>
                  <td><select className="mini" value={u.role} disabled={self} aria-label={`Role for ${u.email}`} onChange={(e) => setAsk(e.target.value === 'admin' ? { u, changes: { role: 'admin' }, text: `Make ${u.email} an admin? They will see every account and can change plans, roles and categories.`, yes: 'Make admin' } : { u, changes: { role: 'user' }, text: `Remove admin access from ${u.email}?`, yes: 'Remove admin access', danger: true })}><option value="user">User</option><option value="admin">Admin</option></select></td>
                  <td>
                    <select className="mini" value={u.plan} aria-label={`Plan for ${u.email}`} onChange={(e) => change(u, { plan: e.target.value })}><option value="free">Free</option><option value="premium">Premium</option></select>
                    {u.plan_ends_at && <span className="fine" style={{ display: 'block' }}>ends {dateLabel(u.plan_ends_at)}</span>}
                  </td>
                  <td><select className="mini" value={u.status} disabled={self} aria-label={`Status for ${u.email}`} onChange={(e) => (e.target.value === 'disabled' ? setAsk({ u, changes: { status: 'disabled' }, text: `Disable ${u.email}? They are signed out everywhere and cannot log in until you set them to Active again.`, yes: 'Disable account', danger: true }) : change(u, { status: 'active' }))}><option value="active">Active</option><option value="disabled">Disabled</option></select></td>
                  <td>{u.profile ? CHOICE_LABELS.intent[u.profile.intent] : '—'}</td>
                  <td className="r">{u.saved}</td>
                  <td>{dateLabel(u.created_at)}</td>
                  <td>{when(u.last_login_at)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="fine">Disabling a user signs them out everywhere. You cannot change your own role or status, so there is always an admin. Changing a plan here is for support cases, such as a refund; it is recorded in the admin log.</p>
    </>
  )
}

const KINDS = {
  choice: ['One answer from a list', 'e.g. Kitchen renovation: fully remodelled or partly updated'],
  multi: ['Any answers from a list', 'e.g. Water heater: storage, instant, solar'],
  count: ['A number of items', 'e.g. Air-conditioner units, adjusted per unit'],
  yesno: ['Yes or no', 'e.g. Corner unit'],
}
const BLANK = { name: '', group_name: 'Renovation', description: '', input_type: 'choice', unit_label: '', max_count: 6, life_years: '', options: [{ label: '', effect_pct: 0 }] }

function CategoryEditor({ start, groups, onSaved, onCancel }) {
  const editing = !!start.category_id
  const [c, setC] = useState(() => (editing ? { ...start, description: start.description || '', unit_label: start.unit_label || '', max_count: start.max_count || 6, life_years: start.life_years ?? '', options: start.options.filter((o) => o.status === 'active') } : BLANK))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const one = c.input_type === 'count' || c.input_type === 'yesno'
  const set = (k) => (e) => setC({ ...c, [k]: e.target.value })
  const setOpt = (i, k, v) => setC({ ...c, options: c.options.map((o, j) => (j === i ? { ...o, [k]: v } : o)) })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    const opts = (one ? c.options.slice(0, 1) : c.options).map((o) => ({ ...(o.option_id ? { option_id: o.option_id } : {}), label: o.label, effect_pct: Number(o.effect_pct) }))
    const body = {
      name: c.name, group_name: c.group_name, description: c.description || null, input_type: c.input_type,
      unit_label: c.input_type === 'count' ? c.unit_label : null, max_count: c.input_type === 'count' ? Number(c.max_count) : null,
      life_years: c.life_years === '' ? null : Number(c.life_years), options: opts,
    }
    try { onSaved(editing ? await adminEditCategory(c.category_id, body) : await adminAddCategory(body)) } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <form className="cat-ed" onSubmit={save} noValidate>
      <h3 className="serif">{editing ? `Edit “${start.name}”` : 'Add a property category'}</h3>
      <div className="pf-two">
        <div className="field"><label htmlFor="c-name">Name users see</label><input id="c-name" className="inp" value={c.name} onChange={set('name')} maxLength={60} /></div>
        <div className="field">
          <label htmlFor="c-group">Group</label>
          <input id="c-group" className="inp" list="c-groups" value={c.group_name} onChange={set('group_name')} maxLength={40} />
          <datalist id="c-groups">{groups.map((g) => <option key={g} value={g} />)}</datalist>
        </div>
      </div>
      <div className="field"><label htmlFor="c-desc">Short explanation <span className="muted">(optional)</span></label><input id="c-desc" className="inp" value={c.description} onChange={set('description')} maxLength={200} /></div>
      <fieldset className="field pf-set">
        <legend className="lab">How users answer{editing && <span className="muted"> (fixed once created)</span>}</legend>
        <div className="kind-grid">
          {Object.entries(KINDS).map(([k, [t, ex]]) => (
            <button key={k} type="button" className="intent" aria-pressed={c.input_type === k} disabled={editing && c.input_type !== k}
              onClick={() => setC({ ...c, input_type: k, options: (k === 'count' || k === 'yesno') ? [{ ...c.options[0], label: c.options[0].label || (k === 'count' ? 'Per unit' : 'Yes') }] : c.options })}>
              <b>{t}</b><span>{ex}</span>
            </button>
          ))}
        </div>
      </fieldset>
      {c.input_type === 'count' && (
        <div className="pf-two">
          <div className="field"><label htmlFor="c-unit">Unit</label><input id="c-unit" className="inp" value={c.unit_label} onChange={set('unit_label')} placeholder="units" maxLength={20} /></div>
          <div className="field"><label htmlFor="c-max">Most a user can enter</label><input id="c-max" className="inp" type="number" min="1" max="10" value={c.max_count} onChange={set('max_count')} /></div>
        </div>
      )}
      <div className="field" style={{ maxWidth: 360 }}>
        <label htmlFor="c-life">Useful life in years <span className="muted">(optional)</span></label>
        <input id="c-life" className="inp" type="number" min="1" max="50" value={c.life_years} onChange={set('life_years')} />
        <p className="help">For work that ages, such as a renovation. Users then give the year it was done, and its effect wears off evenly over this many years. Leave empty for things that do not age, such as the view.</p>
      </div>
      <fieldset className="field pf-set">
        <legend className="lab">{one ? (c.input_type === 'count' ? 'Adjustment per unit' : 'Adjustment when it applies') : 'Answers and their adjustments'}</legend>
        <p className="help" style={{ marginTop: -4 }}>A percentage of the model’s estimate, from −{site.details.max_option_pct}% to +{site.details.max_option_pct}%. All of a user’s details together are limited to ±{site.details.cap_pct}%.</p>
        {(one ? c.options.slice(0, 1) : c.options).map((o, i) => (
          <div key={o.option_id || i} className="opt-row">
            <input className="inp" aria-label={`Answer ${i + 1}`} value={o.label} onChange={(e) => setOpt(i, 'label', e.target.value)} maxLength={60} placeholder={one ? 'Label' : 'Answer'} />
            <div className="unitwrap"><input className="inp" aria-label={`Adjustment for answer ${i + 1}`} type="number" step="0.1" min="-10" max="10" value={o.effect_pct} onChange={(e) => setOpt(i, 'effect_pct', e.target.value)} /><span className="unit">%</span></div>
            {!one && c.options.length > 1 && <button type="button" className="pill sm line" onClick={() => setC({ ...c, options: c.options.filter((_, j) => j !== i) })} aria-label={`Remove answer ${i + 1}`}>Remove</button>}
          </div>
        ))}
        {!one && c.options.length < 12 && <button type="button" className="pill sm line" onClick={() => setC({ ...c, options: [...c.options, { label: '', effect_pct: 0 }] })}>Add an answer</button>}
        {editing && <p className="fine">Changes apply to new predictions. Predictions already made keep the answers and adjustments they used. Removing an answer retires it.</p>}
      </fieldset>
      {err && <p className="err" role="alert">{err}</p>}
      <div className="acts">
        <button className="pill dark" disabled={busy || c.name.trim().length < 2}>{busy && <span className="loading" />}{editing ? 'Save changes' : 'Add category'}</button>
        <button type="button" className="pill line" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

const pctText = (p) => `${p > 0 ? '+' : p < 0 ? '−' : '±'}${Math.abs(p)}%`

function Categories() {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const [edit, setEdit] = useState(null)
  const load = () => adminCategories().then(setData).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  if (!data) return err ? <p className="err" role="alert">{err}</p> : <Loading />
  const cats = data.categories
  const groups = [...new Set(cats.map((c) => c.group_name))]
  const status = async (c, s) => {
    setErr(null); setMsg(null)
    try { await adminCategoryStatus(c.category_id, s); setMsg(`${s === 'retired' ? 'Retired' : 'Restored'} “${c.name}”.`); load() } catch (e) { setErr(e.message) }
  }
  return (
    <>
      <div className="h-head row">
        <p className="muted" style={{ margin: 0, maxWidth: 760 }}>The extra details users can add to a flat, beyond what the sale records hold. Add a category when owners ask for something that is missing. Retiring one stops it being offered; predictions that used it keep it.</p>
        {!edit && <button className="pill dark" onClick={() => setEdit({})}>Add a category</button>}
      </div>
      {edit && <CategoryEditor start={edit} groups={groups} onCancel={() => setEdit(null)} onSaved={(c) => { setEdit(null); setMsg(`Saved “${c.name}”.`); load() }} />}
      {err && <p className="err" role="alert">{err}</p>}
      {msg && <p className="okmsg" role="status">{msg}</p>}
      {groups.map((g) => (
        <section key={g} style={{ marginTop: 26 }}>
          <h2 className="sec">{g}</h2>
          <div className="tbl-scroll"><table className="tbl cats">
            <thead><tr><th>Category</th><th>Answers and adjustments</th><th>Useful life</th><th className="r">Used</th><th className="r">Status</th></tr></thead>
            <tbody>
              {cats.filter((c) => c.group_name === g).map((c) => (
                <tr key={c.category_id} className={c.status === 'retired' ? 'off' : undefined}>
                  <td><b>{c.name}</b><span className="fine" style={{ display: 'block' }}>{KINDS[c.input_type][0]}{c.input_type === 'count' && `, up to ${c.max_count} ${c.unit_label}`}</span></td>
                  <td>{c.options.filter((o) => o.status === 'active').map((o) => <span key={o.option_id} className="opt-pill">{o.label} <b>{pctText(o.effect_pct)}</b></span>)}</td>
                  <td>{c.life_years ? `${c.life_years} years` : '—'}</td>
                  <td className="r">{c.used}</td>
                  <td className="r nowrap">
                    {c.status === 'active' ? (
                      <><button className="pill sm line" onClick={() => setEdit(c)}>Edit</button> <button className="pill sm line" onClick={() => status(c, 'retired')}>Retire</button></>
                    ) : <button className="pill sm line" onClick={() => status(c, 'active')}>Restore</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>
      ))}
    </>
  )
}

const RUN_STATUS = { running: 'Running', no_new_data: 'No new data', published: 'Published', kept_current: 'Kept the live models', failed: 'Failed' }

function Updates() {
  const [u, setU] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { adminUpdates().then(setU).catch((e) => setErr(e.message)) }, [])
  if (!u) return err ? <p className="err" role="alert">{err}</p> : <Loading />
  const v = u.live.valuation, m = u.live.market_outlook
  return (
    <>
      <p className="muted" style={{ marginTop: 0, maxWidth: 820 }}>
        New data reaches the models automatically, so nobody has to retrain them by hand. {u.schedule.schedule}, the server downloads new HDB resale sales and Resale Price Index figures from data.gov.sg, retrains, and tests the new models on the most recent sales.
        A new model goes live only if it is at least as accurate as the one in use. This page shows what happened; there is nothing to approve.
      </p>
      <div className="tiles">
        <div><b>{u.schedule.enabled ? when(u.schedule.next_run) : 'Off'}</b><span>Next run</span></div>
        <div><b>{v.model_id}</b><span>Valuation model, {v.mape_pct}% typical error</span></div>
        <div><b>{m.model_id}</b><span>Market outlook model, data to {m.data.split(' to ')[1]}</span></div>
        <div><b>{u.live.market_level}</b><span>Market level of predictions</span></div>
      </div>
      <h2 className="sec" style={{ marginTop: 30 }}><i className="dot" style={{ background: 'var(--blue)' }} />Run history</h2>
      {u.runs.length === 0 ? <p className="muted">No runs yet. The first runs at the next scheduled time.</p> : (
        <div className="tbl-scroll"><table className="tbl">
          <thead><tr><th>Started</th><th>Trigger</th><th>Result</th><th className="r">New sales</th><th>Valuation model</th><th>Market outlook model</th><th>Note</th></tr></thead>
          <tbody>{u.runs.map((r) => (
            <tr key={r.run_id}>
              <td>{when(r.started_at)}</td><td>{r.trigger === 'schedule' ? 'Schedule' : 'Command'}</td>
              <td><span className={`badge ${r.status === 'published' ? 'b-prem' : r.status === 'failed' ? 'b-bad' : ''}`}>{RUN_STATUS[r.status] || r.status}</span></td>
              <td className="r">{r.new_sales ?? '—'}</td><td>{r.valuation_result || '—'}</td><td>{r.outlook_result || '—'}</td><td>{r.message || ''}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </>
  )
}

export default function AdminPage({ user, tab: wanted, onChanged }) {
  const tab = TABS.some(([id]) => id === wanted) ? wanted : 'overview'
  return (
    <div className="fo">
      <div className="fo-head">
        <div><p className="crumb">Signed in as {user.email}</p><h1 className="serif d2">Admin</h1></div>
        <nav className="seg" aria-label="Admin sections">
          {TABS.map(([id, label]) => <a key={id} className="segl" href={`#/admin/${id}`} aria-current={tab === id ? 'page' : undefined}>{label}</a>)}
        </nav>
      </div>
      {tab === 'overview' && <Overview />}
      {tab === 'users' && <Users me={user} onChanged={onChanged} />}
      {tab === 'categories' && <Categories />}
      {tab === 'updates' && <Updates />}
    </div>
  )
}
