import { useEffect, useRef, useState } from 'react'
import { site, login, signupStart, signupVerify, signupComplete, forgotPassword, resetPassword, demoInbox } from '../api'
import ProfileFields from './ProfileFields'
import { EMPTY_PROFILE, profileComplete } from '../profile'
import { HdbArt } from './ui'

export function PasswordInput({ id, value, onChange, invalid, autoComplete, describedBy }) {
  const [show, setShow] = useState(false)
  return (
    <div className="unitwrap">
      <input id={id} className="inp" type={show ? 'text' : 'password'} value={value} onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete} aria-invalid={invalid || undefined} aria-describedby={describedBy} required maxLength={128} />
      <button type="button" className="show" onClick={() => setShow((s) => !s)} aria-pressed={show}>{show ? 'Hide' : 'Show'}</button>
    </div>
  )
}

const PASSWORD_HELP = 'At least 8 characters, with a letter and a number.'

// Counts down to when another code may be requested.
function useCountdown() {
  const [left, setLeft] = useState(0)
  useEffect(() => {
    if (left <= 0) return
    const t = setTimeout(() => setLeft((n) => n - 1), 1000)
    return () => clearTimeout(t)
  }, [left])
  return [left, setLeft]
}

// Demonstration mode only: shows what the site would have emailed, so the flow can be tried without a mail service.
function DemoInbox({ email, version }) {
  const [msgs, setMsgs] = useState(null)
  useEffect(() => {
    if (!email) return
    let live = true
    const load = () => demoInbox(email).then((m) => live && setMsgs(m)).catch(() => {})
    load()
    const t = setInterval(load, 3000)
    return () => { live = false; clearInterval(t) }
  }, [email, version])
  return (
    <aside className="demo-inbox" aria-label="Demonstration inbox">
      <p className="demo-tag">Test mode</p>
      <p className="small" style={{ marginTop: 0 }}>Email sending is not switched on for this site yet, so messages to <b>{email}</b> appear here, in the browser that signed up with that address.</p>
      {!msgs ? <p className="small"><span className="loading" /> Checking</p> : msgs.length === 0 ? <p className="small muted">Nothing yet.</p> : msgs.slice(0, 2).map((m, i) => (
        <article key={i} className="demo-msg"><b>{m.subject}</b><pre>{m.text}</pre></article>
      ))}
    </aside>
  )
}

function Side({ children }) {
  return (
    <aside className="panel-sun panel-lilac auth-side" aria-label="About accounts">
      {children || (
        <>
          <p className="statement serif">One account, every flat you are thinking about.</p>
          <ul className="ticks">
            <li><b>A dashboard of your own</b> The towns you follow, flats in your budget and what to check next.</li>
            <li><b>Extra details</b> Add renovations and fittings to sharpen your estimate.</li>
            <li><b>Saved predictions</b> Keep the exact figures and come back to them.</li>
            <li><b>Your data</b> Verified email, hashed passwords, and you can delete your account any time.</li>
          </ul>
        </>
      )}
    </aside>
  )
}

// ---------------------------------------------------------------- log in
export function LoginPage({ pending, onAuthed }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { onAuthed((await login(email, password, remember)).user) } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <div className="wf01">
      <form className="col-form" onSubmit={submit} noValidate>
        <h1 className="serif d1">Welcome back</h1>
        <p className="lead">{pending ? 'Log in to continue where you left off.' : 'Log in to open your dashboard.'}</p>
        <div className="field" style={{ marginTop: 34 }}>
          <label htmlFor="l-email">Email</label>
          <input id="l-email" className="inp" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required maxLength={254} />
        </div>
        <div className="field">
          <label htmlFor="l-pass">Password</label>
          <PasswordInput id="l-pass" value={password} onChange={setPassword} autoComplete="current-password" />
          <p className="help"><a href="#/forgot">Forgot your password?</a></p>
        </div>
        <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Keep me logged in on this device</label>
        {err && <p className="err" role="alert" style={{ marginTop: 18 }}>{err}</p>}
        <div className="acts" style={{ marginTop: 26 }}>
          <button className="pill primary lg" disabled={busy || !email || !password}>{busy && <span className="loading" />}Log in</button>
          <span className="muted">New here? <a href="#/signup">Create a free account</a></span>
        </div>
      </form>
      <Side />
    </div>
  )
}

// ---------------------------------------------------------------- create an account
const STEPS = ['Your email', 'Check your email', 'About you']

export function SignupPage({ meta, onAuthed }) {
  const [step, setStep] = useState(0)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [ticket, setTicket] = useState(null)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState(EMPTY_PROFILE)
  const [terms, setTerms] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [info, setInfo] = useState(null)
  const [wait, setWait] = useCountdown()
  const [sent, setSent] = useState(0)
  const top = useRef(null)
  const demo = meta.mail_mode === 'demo'

  useEffect(() => { top.current?.focus() }, [step])

  const act = async (fn) => {
    setBusy(true); setErr(null); setInfo(null)
    try { await fn() } catch (ex) { setErr({ message: ex.message, field: ex.field, code: ex.code }) } finally { setBusy(false) }
  }
  const send = (again = false) => act(async () => {
    const r = await signupStart(email)
    setEmail(r.email); setWait(r.resend_after); setSent((n) => n + 1); setCode('')
    if (again) setInfo('A new code is on its way. Earlier codes no longer work.')
    setStep(1)
  })
  const verify = () => act(async () => {
    const r = await signupVerify(email, code.trim())
    setTicket(r.signup_ticket); setStep(2)
  })
  const finish = () => act(async () => {
    try {
      const r = await signupComplete({ signup_ticket: ticket, name, password, profile, accept_terms: true, remember: false })
      onAuthed(r.user, true)
    } catch (ex) {
      if (ex.code === 'ticket_expired') { setStep(0); setTicket(null) }
      throw ex
    }
  })

  const fieldErr = (f) => (err?.field === f ? err.message : null)
  const ready3 = name.trim() && password.length >= 8 && profileComplete(profile) && terms

  return (
    <div className={`wf01 signup step-${step}`}>
      <div className="col-form">
        <ol className="steps" aria-label="Steps to create an account">
          {STEPS.map((s, i) => <li key={s} aria-current={i === step ? 'step' : undefined} className={i < step ? 'done' : undefined}><span>{i + 1}</span>{s}</li>)}
        </ol>

        {step === 0 && (
          <form onSubmit={(e) => { e.preventDefault(); send() }} noValidate>
            <h1 className="serif d1" tabIndex={-1} ref={top}>Create your free account</h1>
            <p className="lead">First we confirm your email address. We send a 6-digit code, and the account is only made once you enter it.</p>
            <div className="field" style={{ marginTop: 34 }}>
              <label htmlFor="s-email">Email</label>
              <input id="s-email" className="inp" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required maxLength={254}
                aria-invalid={!!fieldErr('email') || undefined} />
            </div>
            {err && <p className="err" role="alert">{err.message}</p>}
            <div className="acts" style={{ marginTop: 22 }}>
              <button className="pill primary lg" disabled={busy || !email.includes('@')}>{busy && <span className="loading" />}Send the code</button>
              <span className="muted">Already have an account? <a href="#/login">Log in</a></span>
            </div>
          </form>
        )}

        {step === 1 && (
          <form onSubmit={(e) => { e.preventDefault(); verify() }} noValidate>
            <h1 className="serif d1" tabIndex={-1} ref={top}>Check your email</h1>
            <p className="lead">If <b>{email}</b> can be used for a new account, a 6-digit code is on its way. It works for {site.codes.minutes} minutes. If this address already has an account, we have emailed it instead.</p>
            <div className="field" style={{ marginTop: 30 }}>
              <label htmlFor="s-code">6-digit code</label>
              <input id="s-code" className="inp code-inp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} aria-invalid={!!fieldErr('code') || undefined} />
            </div>
            {err && <p className="err" role="alert">{err.message}</p>}
            {info && <p className="okmsg" role="status">{info}</p>}
            <div className="acts" style={{ marginTop: 22 }}>
              <button className="pill primary lg" disabled={busy || code.length !== 6}>{busy && <span className="loading" />}Confirm email</button>
              <button type="button" className="pill line" disabled={busy || wait > 0} onClick={() => send(true)}>{wait > 0 ? `Send a new code in ${wait}s` : 'Send a new code'}</button>
              <button type="button" className="pill line" onClick={() => { setStep(0); setErr(null); setInfo(null) }}>Use a different email</button>
            </div>
            <p className="fine" style={{ marginTop: 16 }}>Can’t find it? Check your spam folder. After {site.codes.attempts} wrong tries the code stops working and you can ask for a new one.</p>
          </form>
        )}

        {step === 2 && (
          <form onSubmit={(e) => { e.preventDefault(); if (ready3) finish() }} noValidate>
            <h1 className="serif d1" tabIndex={-1} ref={top}>Tell us about you</h1>
            <p className="lead"><span className="okdot" /> {email} is confirmed. Your answers set up your dashboard.</p>
            <div className="pf-two" style={{ marginTop: 30 }}>
              <div className="field">
                <label htmlFor="s-name">Your name</label>
                <input id="s-name" className="inp" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={100} aria-invalid={!!fieldErr('name') || undefined} />
                {fieldErr('name') && <p className="help bad">{fieldErr('name')}</p>}
              </div>
              <div className="field">
                <label htmlFor="s-pass">Choose a password</label>
                <PasswordInput id="s-pass" value={password} onChange={setPassword} autoComplete="new-password" invalid={!!fieldErr('password')} describedBy="s-pass-help" />
                <p className={`help${fieldErr('password') ? ' bad' : ''}`} id="s-pass-help">{fieldErr('password') || PASSWORD_HELP}</p>
              </div>
            </div>
            <ProfileFields meta={meta} value={profile} onChange={setProfile} err={err} />
            <label className="check" style={{ marginTop: 10 }}>
              <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
              <span>I agree to the <a href="#/terms" target="_blank" rel="noreferrer">terms of use and privacy notice</a>. Estimates are indicative, not formal valuations.</span>
            </label>
            {err && !['name', 'password'].includes(err.field) && <p className="err" role="alert" style={{ marginTop: 14 }}>{err.message}</p>}
            <div className="acts" style={{ marginTop: 24 }}>
              <button className="pill primary lg" disabled={busy || !ready3}>{busy && <span className="loading" />}Create my account</button>
              {!ready3 && <span className="muted">{!profileComplete(profile) ? 'Answer each question and choose at least one town.' : !terms ? 'Agree to the terms to continue.' : 'Enter your name and a password.'}</span>}
            </div>
          </form>
        )}
      </div>
      {demo && step === 1 ? <DemoInbox email={email} version={sent} /> : (
        <Side>
          {step === 2 ? (
            <>
              <p className="statement serif">Your dashboard follows your answers.</p>
              <ul className="ticks">
                <li><b>Buying</b> Towns in your budget, HDB eligibility notes for your situation and a quick check before you offer.</li>
                <li><b>Selling</b> Straight to your flat with its renovations and fittings, and what nearby flats sell for.</li>
                <li><b>Investing or exploring</b> The towns you follow and where prices are heading.</li>
              </ul>
              <HdbArt />
            </>
          ) : null}
        </Side>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- forgotten password
export function ForgotPage({ meta, onDone }) {
  const [step, setStep] = useState(0)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [wait, setWait] = useCountdown()
  const [sent, setSent] = useState(0)
  const act = async (fn) => {
    setBusy(true); setErr(null)
    try { await fn() } catch (ex) { setErr({ message: ex.message, field: ex.field }) } finally { setBusy(false) }
  }
  const send = () => act(async () => { const r = await forgotPassword(email); setEmail(r.email); setWait(r.resend_after); setSent((n) => n + 1); setStep(1) })
  const reset = () => act(async () => { await resetPassword(email, code, password); onDone() })
  return (
    <div className="wf01">
      <div className="col-form">
        {step === 0 ? (
          <form onSubmit={(e) => { e.preventDefault(); send() }} noValidate>
            <h1 className="serif d1">Reset your password</h1>
            <p className="lead">Enter the email you signed up with. If it has an account, we will email a 6-digit code to reset the password.</p>
            <div className="field" style={{ marginTop: 34 }}>
              <label htmlFor="f-email">Email</label>
              <input id="f-email" className="inp" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" maxLength={254} />
            </div>
            {err && <p className="err" role="alert">{err.message}</p>}
            <div className="acts" style={{ marginTop: 22 }}>
              <button className="pill primary lg" disabled={busy || !email.includes('@')}>{busy && <span className="loading" />}Email me a code</button>
              <a className="pill line" href="#/login">Back to log in</a>
            </div>
          </form>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); reset() }} noValidate>
            <h1 className="serif d1">Choose a new password</h1>
            <p className="lead">If <b>{email}</b> has an account, a code is on its way. It works for {site.codes.minutes} minutes. Resetting logs you out on every device.</p>
            <div className="field" style={{ marginTop: 30 }}>
              <label htmlFor="f-code">6-digit code</label>
              <input id="f-code" className="inp code-inp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
            </div>
            <div className="field">
              <label htmlFor="f-pass">New password</label>
              <PasswordInput id="f-pass" value={password} onChange={setPassword} autoComplete="new-password" describedBy="f-pass-help" invalid={err?.field === 'password'} />
              <p className="help" id="f-pass-help">{PASSWORD_HELP}</p>
            </div>
            {err && <p className="err" role="alert">{err.message}</p>}
            <div className="acts" style={{ marginTop: 22 }}>
              <button className="pill primary lg" disabled={busy || code.length !== 6 || password.length < 8}>{busy && <span className="loading" />}Reset password</button>
              <button type="button" className="pill line" disabled={busy || wait > 0} onClick={send}>{wait > 0 ? `Send a new code in ${wait}s` : 'Send a new code'}</button>
              <button type="button" className="pill line" onClick={() => { setStep(0); setErr(null); setCode('') }}>Use a different email</button>
            </div>
          </form>
        )}
      </div>
      {meta.mail_mode === 'demo' && step === 1 ? <DemoInbox email={email} version={sent} /> : <Side />}
    </div>
  )
}

// ---------------------------------------------------------------- terms (linked from sign-up)
export function TermsPage() {
  return (
    <div className="n-index h-wrap terms">
      <h1 className="h-h1">Terms of use and privacy notice</h1>
      <p className="h-lede">The short version of what you agree to when you create an account.</p>
      <h2 className="h-h2">Estimates</h2>
      <p>Prices and predictions are indicative estimates from statistical models and public data. They are not formal valuations and not financial advice. Check with HDB, a licensed valuer or a financial adviser before you decide.</p>
      <h2 className="h-h2">What we collect and why</h2>
      <ul>
        <li><b>Email address</b>: to sign you in, send codes and tell you about changes to your account.</li>
        <li><b>Profile answers</b>: age range, marital status, household size, goal, budget, towns and flat types choose what your dashboard shows. Gender is only counted in anonymous totals.</li>
        <li><b>Flats you check</b>: the details you enter, including extra details, and the results, so you can reopen and compare them.</li>
      </ul>
      <p>We do not sell your data or share it with agents. Administrators see account details to support you and only totals of profile answers.</p>
      <h2 className="h-h2">Your choices</h2>
      <p>You can change your profile at any time on your account page, turn market emails off, and delete your account. Deleting it removes your profile, your predictions and your saved list.</p>
    </div>
  )
}
