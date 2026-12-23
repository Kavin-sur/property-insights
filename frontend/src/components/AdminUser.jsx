import { useEffect, useState } from 'react'
import { adminUser, adminEditUser, adminUpdateUser, adminSendReset, adminSignOutUser, adminDeleteUser, dateLabel, flatLabel, sgd } from '../api'
import { ACTIONS, when } from '../admin'
import { EMPTY_PROFILE, profileComplete } from '../profile'
import ProfileFields from './ProfileFields'

const dot = (color) => <i className="dot" style={{ background: `var(--${color})` }} />

// A change of access waiting for the admin's yes.
function Confirm({ ask, busy, onYes, onNo }) {
  return (
    <div className="confirm-box" role="alertdialog" aria-label="Confirm the change" style={{ margin: '18px 0' }}>
      <p style={{ marginTop: 0 }}>{ask.text}</p>
      <div className="acts" style={{ marginTop: 0 }}>
        <button type="button" className="pill line" onClick={onNo} autoFocus>Cancel</button>
        <button type="button" className={`pill ${ask.danger ? 'danger' : 'dark'}`} disabled={busy} onClick={onYes}>{busy && <span className="loading" />}{ask.yes}</button>
      </div>
    </div>
  )
}

function Details({ page, me, meta, onSaved }) {
  const u = page.user
  const self = u.user_id === me.user_id
  const [name, setName] = useState(u.name)
  const [email, setEmail] = useState(u.email)
  const [p, setP] = useState({ ...EMPTY_PROFILE, ...(u.profile || {}) })
  const [editing, setEditing] = useState(!!u.profile)
  const [ask, setAsk] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const moved = email.trim().toLowerCase() !== u.email
  const save = async () => {
    setBusy(true); setMsg(null); setAsk(null)
    const profile = editing ? Object.fromEntries(Object.keys(EMPTY_PROFILE).map((k) => [k, p[k]])) : null
    try {
      const next = await adminEditUser(u.user_id, { name, email, profile })
      setEmail(next.user.email); setName(next.user.name)
      onSaved(next)
      setMsg({ ok: true, text: 'Changes saved.' })
    } catch (ex) {
      setMsg({ ok: false, text: ex.message, message: ex.message, field: ex.field })
    } finally {
      setBusy(false)
    }
  }
  const submit = (e) => {
    e.preventDefault()
    if (moved) setAsk({ text: `Change this account’s email from ${u.email} to ${email.trim()}? Both addresses are notified and the user is signed out.`, yes: 'Change email' })
    else save()
  }
  return (
    <form className="acc-sec" onSubmit={submit} noValidate>
      <h2 className="sec">{dot('lilac')}Details</h2>
      <div className="pf-two">
        <div className="field">
          <label htmlFor="au-name">Name</label>
          <input id="au-name" className="inp" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} aria-invalid={msg?.field === 'name' || undefined} />
        </div>
        <div className="field">
          <label htmlFor="au-email">Email</label>
          <input id="au-email" className="inp" type="email" value={email} disabled={self} onChange={(e) => setEmail(e.target.value)} maxLength={254} aria-invalid={msg?.field === 'email' || undefined} />
        </div>
      </div>
      {editing ? <ProfileFields meta={meta} value={p} onChange={setP} err={msg && !msg.ok ? msg : null} support /> : (
        <p className="muted">No profile yet. <button type="button" className="linkbtn" onClick={() => setEditing(true)}>Add one</button></p>
      )}
      {ask && <Confirm ask={ask} busy={busy} onYes={save} onNo={() => setAsk(null)} />}
      {msg && <p className={msg.ok ? 'okmsg' : 'err'} role={msg.ok ? 'status' : 'alert'} style={{ marginTop: 14 }}>{msg.text}</p>}
      {!ask && <button className="pill dark" style={{ marginTop: 16 }} disabled={busy || !name.trim() || !email.includes('@') || (editing && !profileComplete(p))}>{busy && <span className="loading" />}Save changes</button>}
    </form>
  )
}

function DeleteUser({ user, onDeleted }) {
  const [open, setOpen] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const go = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { await adminDeleteUser(user.user_id, typed); onDeleted() } catch (ex) { setErr(ex.message); setBusy(false) }
  }
  return (
    <section className="acc-sec" style={{ maxWidth: 620 }}>
      <h2 className="sec">{dot('coral')}Delete account</h2>
      <p className="muted" style={{ marginTop: 0 }}>Permanently deletes the user’s profile, predictions and saved list, and ends any subscription.</p>
      {!open ? <button className="pill line" onClick={() => setOpen(true)}>Delete this account</button> : (
        <form className="confirm-box" onSubmit={go} noValidate>
          <div className="field">
            <label htmlFor="au-del">Type {user.email} to confirm</label>
            <input id="au-del" className="inp" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
          </div>
          {err && <p className="err" role="alert">{err}</p>}
          <div className="acts">
            <button type="button" className="pill line" onClick={() => { setOpen(false); setTyped(''); setErr(null) }}>Cancel</button>
            <button className="pill danger" disabled={busy || typed.trim().toLowerCase() !== user.email}>{busy && <span className="loading" />}Delete account</button>
          </div>
        </form>
      )}
    </section>
  )
}

export default function AdminUser({ id, me, meta, onChanged, onDeleted }) {
  const [page, setPage] = useState(null)
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const [ask, setAsk] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { adminUser(id).then(setPage).catch((e) => setErr(e.message)) }, [id])

  const back = <p style={{ margin: '0 0 18px' }}><a href="#/admin/users">All users</a></p>
  if (!page) return <>{back}{err ? <p className="err" role="alert">{err}</p> : <p><span className="loading" /> Loading</p>}</>

  const u = page.user
  const self = u.user_id === me.user_id
  const sub = page.subscription
  const show = (next) => { setPage(next); if (self) onChanged(next.user) }
  const act = async (fn, done) => {
    setBusy(true); setErr(null); setMsg(null)
    try { show(await fn()); setMsg(done) } catch (e) { setErr(e.message) } finally { setBusy(false); setAsk(null) }
  }
  const set = (changes, done) => act(async () => { await adminUpdateUser(id, changes); return adminUser(id) }, done)
  const confirm = (a) => { setErr(null); setMsg(null); setAsk(a) }

  const role = u.role === 'admin'
    ? { text: `Remove admin access from ${u.email}?`, yes: 'Remove admin access', danger: true, run: () => set({ role: 'user' }, 'Admin access removed.') }
    : { text: `Make ${u.email} an admin? They will be able to manage every account and property category.`, yes: 'Make admin', run: () => set({ role: 'admin' }, 'This user is now an admin.') }
  const plan = u.plan === 'premium'
    ? { text: `End Premium for ${u.email} now? They return to the Free plan straight away.`, yes: 'End Premium', danger: true, run: () => set({ plan: 'free' }, 'Premium ended.') }
    : { text: `Give ${u.email} Premium at no charge?`, yes: 'Give Premium', run: () => set({ plan: 'premium' }, 'Premium is on.') }
  const status = u.status === 'active'
    ? { text: `Disable ${u.email}? They are signed out and cannot log in until you enable the account again.`, yes: 'Disable account', danger: true, run: () => set({ status: 'disabled' }, 'Account disabled.') }
    : { text: `Enable ${u.email}? They can log in again.`, yes: 'Enable account', run: () => set({ status: 'active' }, 'Account enabled.') }
  const reset = { text: `Email a password reset to ${u.email}?`, yes: 'Send reset email', run: () => act(() => adminSendReset(id), 'Password reset sent.') }
  const signOut = { text: `Sign ${u.email} out on every device?`, yes: 'Sign out everywhere', run: () => act(() => adminSignOutUser(id), 'Signed out on every device.') }

  return (
    <div className="admin-user">
      {back}
      <h2 className="serif d2" style={{ margin: 0 }}>{u.name}</h2>
      <p className="au-tags">
        <span className={`badge ${u.status === 'active' ? '' : 'b-bad'}`}>{u.status === 'active' ? 'Active' : 'Disabled'}</span>
        <span className={`badge ${u.plan === 'premium' ? 'b-prem' : ''}`}>{u.plan === 'premium' ? 'Premium' : 'Free'}</span>
        {u.role === 'admin' && <span className="badge b-admin">Admin</span>}
        {self && <span className="badge">You</span>}
      </p>

      <div className="acts stack">
        {!self && <button className="pill line" onClick={() => confirm(reset)} disabled={u.status !== 'active'}>Send password reset</button>}
        {!self && <button className="pill line" onClick={() => confirm(signOut)} disabled={!page.sessions}>Sign out everywhere</button>}
        <button className="pill line" onClick={() => confirm(plan)}>{plan.yes}</button>
        {!self && <button className="pill line" onClick={() => confirm(role)}>{role.yes}</button>}
        {!self && <button className="pill line" onClick={() => confirm(status)}>{status.yes}</button>}
      </div>
      {ask && <Confirm ask={ask} busy={busy} onYes={ask.run} onNo={() => setAsk(null)} />}
      {err && <p className="err" role="alert">{err}</p>}
      {msg && <p className="okmsg" role="status">{msg}</p>}

      <div className="au-top" style={{ marginTop: 34 }}>
        <section>
          <h2 className="sec">{dot('sky')}Account</h2>
          <dl className="facts-list">
            <div><dt>Email</dt><dd>{u.email}</dd></div>
            <div><dt>Email verified</dt><dd>{when(u.email_verified_at)}</dd></div>
            <div><dt>Joined</dt><dd>{when(u.created_at)}</dd></div>
            <div><dt>Last login</dt><dd>{when(u.last_login_at)}</dd></div>
            <div><dt>Logged in on</dt><dd>{page.sessions} {page.sessions === 1 ? 'device' : 'devices'}</dd></div>
            <div><dt>Account ID</dt><dd>{u.user_id}</dd></div>
          </dl>
        </section>
        <section>
          <h2 className="sec">{dot('coral')}Plan</h2>
          <dl className="facts-list">
            <div><dt>Plan</dt><dd>{sub ? `Premium, ${sub.source === 'paid' ? 'paid by the user' : 'given by an admin'}` : 'Free'}</dd></div>
            {sub && <div><dt>Started</dt><dd>{dateLabel(sub.started_at)}</dd></div>}
            {sub && <div><dt>{sub.renews ? 'Renews' : 'Ends'}</dt><dd>{dateLabel(sub.period_end)}</dd></div>}
            <div><dt>Flats checked</dt><dd>{page.flats_checked}</dd></div>
            <div><dt>Saved</dt><dd>{page.saved}</dd></div>
          </dl>
        </section>
      </div>

      <Details page={page} me={me} meta={meta} onSaved={show} />

      <section className="acc-sec">
        <h2 className="sec">{dot('blue')}Recent predictions</h2>
        {page.predictions.length === 0 ? <p className="muted">None yet.</p> : (
          <div className="tbl-scroll"><table className="tbl">
            <thead><tr><th>Made</th><th>Flat</th><th>Type</th><th className="r">Estimate</th><th>Saved</th></tr></thead>
            <tbody>{page.predictions.map((x) => (
              <tr key={x.prediction_id}><td>{when(x.created_at)}</td><td>{x.address}</td><td>{flatLabel(x.flat_type)}</td><td className="r">{sgd(x.estimated_price)}</td><td>{x.saved_at ? 'Yes' : 'No'}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </section>

      <section className="acc-sec">
        <h2 className="sec">{dot('mint')}Payments</h2>
        {page.payments.length === 0 ? <p className="muted">None yet.</p> : (
          <div className="tbl-scroll"><table className="tbl">
            <thead><tr><th>Date</th><th className="r">Amount</th><th>Result</th></tr></thead>
            <tbody>{page.payments.map((x, i) => <tr key={i}><td>{when(x.created_at)}</td><td className="r">S${x.amount_sgd.toFixed(2)}</td><td>{x.outcome === 'succeeded' ? 'Paid' : 'Failed, not charged'}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>

      <section className="acc-sec">
        <h2 className="sec">{dot('lilac')}Admin history</h2>
        {page.history.length === 0 ? <p className="muted">No admin changes yet.</p> : (
          <div className="tbl-scroll"><table className="tbl">
            <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Detail</th></tr></thead>
            <tbody>{page.history.map((x, i) => <tr key={i}><td>{when(x.created_at)}</td><td>{x.admin}</td><td>{ACTIONS[x.action] || x.action}</td><td>{x.detail}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>

      {!self && <DeleteUser user={u} onDeleted={onDeleted} />}
    </div>
  )
}
