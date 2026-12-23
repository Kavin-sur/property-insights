import { useState } from 'react'
import { changePassword, updateProfile, deleteAccount, dateLabel } from '../api'
import { PasswordInput } from './AuthPages'
import ProfileFields from './ProfileFields'
import { EMPTY_PROFILE, profileComplete } from '../profile'

const PASSWORD_HELP = 'At least 8 characters, with a letter and a number.'

function Profile({ meta, user, onChanged }) {
  const start = { ...EMPTY_PROFILE, ...(user.profile || {}) }
  const [name, setName] = useState(user.name)
  const [p, setP] = useState(start)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true); setMsg(null)
    const { age_range, marital_status, gender, household_size, intent, budget_range, towns, flat_types, marketing_opt_in } = p
    try {
      const r = await updateProfile(name, { age_range, marital_status, gender, household_size, intent, budget_range, towns, flat_types, marketing_opt_in })
      onChanged(r.user)
      setMsg({ ok: true, text: 'Saved. Your dashboard now follows these answers.' })
    } catch (ex) {
      setMsg({ ok: false, text: ex.message, field: ex.field })
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={save} noValidate className="acc-sec">
      <h2 className="sec"><i className="dot" style={{ background: 'var(--sun)', outline: '1.5px solid #000' }} />Your profile</h2>
      <p className="muted" style={{ marginTop: 0 }}>These answers decide what your dashboard shows.</p>
      <div className="field" style={{ maxWidth: 420 }}>
        <label htmlFor="pr-name">Name</label>
        <input id="pr-name" className="inp" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} autoComplete="name" />
      </div>
      <ProfileFields meta={meta} value={p} onChange={setP} err={msg && !msg.ok ? msg : null} />
      {msg && <p className={msg.ok ? 'okmsg' : 'err'} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
      <button className="pill dark" disabled={busy || !name.trim() || !profileComplete(p)} style={{ marginTop: 14 }}>{busy && <span className="loading" />}Save profile</button>
    </form>
  )
}

function Password() {
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setMsg(null)
    try {
      await changePassword(cur, next)
      setCur(''); setNext('')
      setMsg({ ok: true, text: 'Password changed. Other devices have been logged out, and we emailed you a confirmation.' })
    } catch (ex) {
      setMsg({ ok: false, text: ex.message, field: ex.field })
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} noValidate className="acc-sec" style={{ maxWidth: 520 }}>
      <h2 className="sec"><i className="dot" style={{ background: 'var(--blue)' }} />Change password</h2>
      <div className="field">
        <label htmlFor="p-cur">Current password</label>
        <PasswordInput id="p-cur" value={cur} onChange={setCur} autoComplete="current-password" invalid={msg?.field === 'current_password'} />
      </div>
      <div className="field">
        <label htmlFor="p-new">New password</label>
        <PasswordInput id="p-new" value={next} onChange={setNext} autoComplete="new-password" invalid={msg?.field === 'password'} describedBy="p-new-help" />
        <p className="help" id="p-new-help">{PASSWORD_HELP}</p>
      </div>
      {msg && <p className={msg.ok ? 'okmsg' : 'err'} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
      <button className="pill dark" disabled={busy || !cur || !next} style={{ marginTop: 14 }}>Change password</button>
    </form>
  )
}

function Delete({ user, onDeleted }) {
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const go = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { await deleteAccount(password); onDeleted() } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <section className="acc-sec" style={{ maxWidth: 620 }}>
      <h2 className="sec"><i className="dot" style={{ background: 'var(--coral)' }} />Delete your account</h2>
      <p className="muted" style={{ marginTop: 0 }}>This removes your profile, every prediction you made and your saved list, and ends any subscription. It cannot be undone.</p>
      {user.role === 'admin' && <p className="small">Admin accounts can be deleted only while another admin remains.</p>}
      {!open ? <button className="pill line" onClick={() => setOpen(true)}>Delete my account</button> : (
        <form onSubmit={go} noValidate className="confirm-box">
          <div className="field">
            <label htmlFor="d-pass">Enter your password to confirm</label>
            <PasswordInput id="d-pass" value={password} onChange={setPassword} autoComplete="current-password" />
          </div>
          {err && <p className="err" role="alert">{err}</p>}
          <div className="acts">
            <button type="button" className="pill line" onClick={() => { setOpen(false); setPassword(''); setErr(null) }}>Keep my account</button>
            <button className="pill danger" disabled={busy || !password}>{busy && <span className="loading" />}Delete everything</button>
          </div>
        </form>
      )}
    </section>
  )
}

export default function AccountPage({ meta, user, onChanged, onLogout, onDeleted }) {
  const plan = user.role === 'admin' ? 'Admin (every feature)' : user.plan === 'premium' ? 'Premium' : 'Free'
  return (
    <div className="fo account">
      <div className="fo-head">
        <div><p className="crumb">Account</p><h1 className="serif d2">{user.name}</h1></div>
        <div className="acts" style={{ margin: 0 }}>
          <a className="pill line" href="#/premium">{user.plan === 'premium' ? 'Manage subscription' : 'Get Premium'}</a>
          <button className="pill line" onClick={onLogout}>Log out</button>
        </div>
      </div>
      <dl className="facts-list">
        <div><dt>Email</dt><dd>{user.email} {user.email_verified && <span className="ftag free">Verified</span>}</dd></div>
        <div><dt>Plan</dt><dd>{plan}{user.plan_ends_at && <>, ends {dateLabel(user.plan_ends_at)}</>}{user.plan_renews_at && <>, renews {dateLabel(user.plan_renews_at)}</>}</dd></div>
        <div><dt>Member since</dt><dd>{dateLabel(user.created_at)}</dd></div>
      </dl>
      <Profile meta={meta} user={user} onChanged={onChanged} />
      <Password />
      <Delete user={user} onDeleted={onDeleted} />
    </div>
  )
}
