import { useState } from 'react'
import { login, register, changePassword, dateLabel } from '../api'

function PasswordInput({ id, value, onChange, invalid, autoComplete, describedBy }) {
  const [show, setShow] = useState(false)
  return (
    <div className="unitwrap">
      <input id={id} className="inp" type={show ? 'text' : 'password'} value={value} onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete} aria-invalid={invalid || undefined} aria-describedby={describedBy} required maxLength={128} />
      <button type="button" className="show" onClick={() => setShow((s) => !s)} aria-pressed={show}>{show ? 'Hide' : 'Show'}</button>
    </div>
  )
}

function AuthForm({ mode, pending, onAuthed }) {
  const [tab, setTab] = useState(mode)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const isNew = tab === 'register'
  const verb = isNew ? 'Create account' : 'Log in'

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      const r = isNew ? await register(name, email, password) : await login(email, password, remember)
      onAuthed(r.user, r.claimed)
    } catch (ex) {
      setErr({ message: ex.message, field: ex.field })
    } finally {
      setBusy(false)
    }
  }
  const bad = (f) => err?.field === f

  return (
    <form className="col-form" onSubmit={submit} noValidate>
      <h1 className="serif d1">{isNew ? 'Create a free account' : 'Welcome back'}</h1>
      <p className="lead">{pending?.save ? 'Log in or create an account to save this prediction. It will be saved as soon as you are in.' : 'Save predictions, reopen them later and manage your plan.'}</p>
      <div className="seg" role="group" aria-label="Account" style={{ margin: '28px 0 30px' }}>
        <button type="button" aria-pressed={!isNew} onClick={() => { setTab('login'); setErr(null) }}>Log in</button>
        <button type="button" aria-pressed={isNew} onClick={() => { setTab('register'); setErr(null) }}>Create account</button>
      </div>
      {isNew && (
        <div className="field">
          <label htmlFor="a-name">Your name</label>
          <input id="a-name" className="inp" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={60}
            aria-invalid={bad('name') || undefined} required />
        </div>
      )}
      <div className="field">
        <label htmlFor="a-email">Email</label>
        <input id="a-email" className="inp" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email"
          aria-invalid={bad('email') || undefined} required maxLength={254} />
      </div>
      <div className="field">
        <label htmlFor="a-pass">Password</label>
        <PasswordInput id="a-pass" value={password} onChange={setPassword} invalid={bad('password')}
          autoComplete={isNew ? 'new-password' : 'current-password'} describedBy={isNew ? 'a-pass-help' : undefined} />
        {isNew && <p className="help" id="a-pass-help">At least 8 characters, with a letter and a number.</p>}
      </div>
      {!isNew && (
        <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Keep me logged in on this device</label>
      )}
      {err && <p className="err" role="alert" style={{ marginTop: 18 }}>{err.message}</p>}
      <div className="acts" style={{ marginTop: 26 }}>
        <button className="pill primary lg" disabled={busy}>{busy ? <span className="loading" /> : null}{pending?.save ? `${verb} and save` : verb}</button>
      </div>
    </form>
  )
}

function AccountDetails({ user, onLogout }) {
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const plan = user.role === 'admin' ? 'Admin (every feature)' : user.plan === 'premium' ? 'Premium' : 'Free'

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setMsg(null)
    try {
      await changePassword(cur, next)
      setCur(''); setNext('')
      setMsg({ ok: true, text: 'Password changed. Other devices have been logged out.' })
    } catch (ex) {
      setMsg({ ok: false, text: ex.message, field: ex.field })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="col-form">
      <h1 className="serif d1">Your account</h1>
      <dl className="facts-list">
        <div><dt>Name</dt><dd>{user.name}</dd></div>
        <div><dt>Email</dt><dd>{user.email}</dd></div>
        <div><dt>Plan</dt><dd>{plan}{user.plan_ends_at && <>, ends {dateLabel(user.plan_ends_at)}</>}{user.plan_renews_at && <>, renews {dateLabel(user.plan_renews_at)}</>}</dd></div>
        <div><dt>Member since</dt><dd>{dateLabel(user.created_at)}</dd></div>
      </dl>
      <div className="acts">
        <a className="pill dark" href="#/saved">Saved predictions</a>
        <a className="pill line" href="#/premium">{user.plan === 'premium' ? 'Manage subscription' : 'Get Premium'}</a>
        <button className="pill line" onClick={onLogout}>Log out</button>
      </div>

      <form onSubmit={submit} noValidate style={{ marginTop: 48, maxWidth: 520 }}>
        <h2 className="sec">Change password</h2>
        <div className="field">
          <label htmlFor="p-cur">Current password</label>
          <PasswordInput id="p-cur" value={cur} onChange={setCur} autoComplete="current-password" invalid={msg?.field === 'current_password'} />
        </div>
        <div className="field">
          <label htmlFor="p-new">New password</label>
          <PasswordInput id="p-new" value={next} onChange={setNext} autoComplete="new-password" invalid={msg?.field === 'password'} describedBy="p-new-help" />
          <p className="help" id="p-new-help">At least 8 characters, with a letter and a number.</p>
        </div>
        {msg && <p className={msg.ok ? 'okmsg' : 'err'} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
        <button className="pill dark" disabled={busy || !cur || !next} style={{ marginTop: 14 }}>Change password</button>
      </form>
    </div>
  )
}

export default function AccountPage({ user, mode, pending, onAuthed, onLogout }) {
  return (
    <div className="wf01">
      {user ? <AccountDetails user={user} onLogout={onLogout} /> : <AuthForm key={mode} mode={mode} pending={pending} onAuthed={onAuthed} />}
      <aside className="panel-sun panel-lilac" aria-label="What an account gives you">
        <p className="statement serif">A free account keeps your predictions. Premium looks further ahead.</p>
        <ul className="ticks">
          <li><b>Free account</b> Save predictions with the exact figures, reopen or delete them any time.</li>
          <li><b>Premium</b> The 5 and 10-year predictions, every economic scenario, the full factor breakdown, comparisons and a PDF summary report.</li>
          <li><b>Your data</b> Passwords are stored only as salted hashes, and you stay signed in with a secure cookie.</li>
        </ul>
      </aside>
    </div>
  )
}
