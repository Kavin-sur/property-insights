import { CHOICE_LABELS, flatLabel, townLabel } from '../api'

const INTENT_HELP = {
  buying: 'Towns in your budget, HDB eligibility notes and a quick check before you make an offer.',
  selling: 'What your flat is worth with its renovations, and what buyers are paying nearby.',
  investing: 'Where prices have grown most and where they could go next.',
  exploring: 'How prices are moving in the towns you are curious about.',
}

function Chips({ name, label, options, value, onChange, labels, error, help }) {
  return (
    <fieldset className="field pf-set" aria-invalid={!!error || undefined}>
      <legend className="lab">{label}</legend>
      {help && <p className="help" style={{ marginTop: -4 }}>{help}</p>}
      <div className="chips">
        {options.map((o) => (
          <button key={o} type="button" className="chip" name={name} aria-pressed={value === o} onClick={() => onChange(o)}>
            {labels ? labels[o] : o}
          </button>
        ))}
      </div>
      {error && <p className="help bad">{error}</p>}
    </fieldset>
  )
}

// The profile questions, for sign-up and for the account page. `err` is the server's {field, message}.
export default function ProfileFields({ meta, value, onChange, err }) {
  const c = meta.profile_choices
  const set = (k) => (v) => onChange({ ...value, [k]: v })
  const bad = (k) => (err?.field === k ? err.message : null)
  const toggle = (k, item, max) => {
    const has = value[k].includes(item)
    if (!has && max && value[k].length >= max) return
    onChange({ ...value, [k]: has ? value[k].filter((x) => x !== item) : [...value[k], item] })
  }
  return (
    <>
      <fieldset className="field pf-set">
        <legend className="lab">What brings you here?</legend>
        <div className="intent-grid">
          {c.intent.map((o) => (
            <button key={o} type="button" className="intent" aria-pressed={value.intent === o} onClick={() => set('intent')(o)}>
              <b>{CHOICE_LABELS.intent[o]}</b><span>{INTENT_HELP[o]}</span>
            </button>
          ))}
        </div>
        {bad('intent') && <p className="help bad">{bad('intent')}</p>}
      </fieldset>

      <fieldset className="field pf-set" aria-invalid={!!bad('towns') || undefined}>
        <legend className="lab">Areas of Singapore you are interested in</legend>
        <p className="help" style={{ marginTop: -4 }}>Choose 1 to {c.max_towns} towns. Your dashboard follows them. {value.towns.length > 0 && <b>{value.towns.length} chosen.</b>}</p>
        {Object.entries(meta.town_regions).map(([region, towns]) => (
          <div key={region} className="pf-region">
            <span className="pf-rlab">{region}</span>
            <div className="chips">
              {towns.map((t) => {
                const on = value.towns.includes(t)
                const full = !on && value.towns.length >= c.max_towns
                return <button key={t} type="button" className="chip" aria-pressed={on} disabled={full} onClick={() => toggle('towns', t, c.max_towns)}>{townLabel(t)}</button>
              })}
            </div>
          </div>
        ))}
        {bad('towns') && <p className="help bad">{bad('towns')}</p>}
      </fieldset>

      <Chips name="budget" label="Budget for a flat" options={c.budget_range} labels={CHOICE_LABELS.budget_range} value={value.budget_range} onChange={set('budget_range')} error={bad('budget_range')}
        help={value.intent === 'selling' ? 'If you are also buying your next flat. Otherwise choose “Not sure yet”.' : null} />

      <fieldset className="field pf-set">
        <legend className="lab">Flat types you are interested in <span className="muted">(optional)</span></legend>
        <div className="chips">
          {meta.flat_types.map((t) => <button key={t} type="button" className="chip" aria-pressed={value.flat_types.includes(t)} onClick={() => toggle('flat_types', t)}>{flatLabel(t)}</button>)}
        </div>
        {bad('flat_types') && <p className="help bad">{bad('flat_types')}</p>}
      </fieldset>

      <div className="pf-two">
        <Chips name="age" label="Age range" options={c.age_range} value={value.age_range} onChange={set('age_range')} error={bad('age_range')} />
        <Chips name="marital" label="Marital status" options={c.marital_status} labels={CHOICE_LABELS.marital_status} value={value.marital_status} onChange={set('marital_status')} error={bad('marital_status')} />
        <Chips name="household" label="People in your household" options={c.household_size} labels={CHOICE_LABELS.household_size} value={value.household_size} onChange={set('household_size')} error={bad('household_size')} />
        <Chips name="gender" label="Gender" options={c.gender} labels={CHOICE_LABELS.gender} value={value.gender} onChange={set('gender')} error={bad('gender')} />
      </div>
      <p className="fine" style={{ marginTop: -6 }}>
        Age and marital status decide which HDB eligibility notes you see; household size suggests a flat type when you choose none.
        Gender is only counted in anonymous totals and never changes what you see. You can change any answer later on your account page.
      </p>

      <label className="check" style={{ marginTop: 14 }}>
        <input type="checkbox" checked={value.marketing_opt_in} onChange={(e) => set('marketing_opt_in')(e.target.checked)} />
        Email me occasional market updates (optional)
      </label>
    </>
  )
}
