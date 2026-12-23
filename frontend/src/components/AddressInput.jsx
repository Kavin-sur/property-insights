import { useEffect, useRef, useState } from 'react'
import { searchAddresses, titleCase } from '../api'

// Address or postal code field. Suggestions come from the backend's block list.
export default function AddressInput({ value, onChange, onSelect, error }) {
  const [hits, setHits] = useState([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [none, setNone] = useState(false) // the search ran and found nothing
  const boxRef = useRef(null)

  useEffect(() => {
    if (!value || value.trim().length < 2) { setHits([]); setNone(false); return }
    const ctrl = new AbortController()
    const t = setTimeout(() => {
      searchAddresses(value, ctrl.signal).then((h) => { setHits(h); setActive(0); setNone(h.length === 0) }).catch(() => {})
    }, 160)
    return () => { clearTimeout(t); ctrl.abort() }
  }, [value])

  useEffect(() => {
    const close = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const choose = (h) => { onSelect(h); setOpen(false) }
  const onKey = (e) => {
    if (e.key === 'Enter' && (!open || !hits.length)) { e.preventDefault(); if (/^\d{6}$/.test(value.trim())) onSelect({ address: value.trim() }); return }
    if (!open || !hits.length) return
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
    if (e.key === 'Enter') { e.preventDefault(); choose(hits[active]) }
    if (e.key === 'Escape') setOpen(false)
  }
  const show = open && hits.length > 0

  return (
    <div className="combo" ref={boxRef}>
      <input
        id="address" type="text" autoComplete="off" role="combobox" className="inp"
        aria-expanded={show} aria-controls="address-list" aria-invalid={!!error}
        aria-activedescendant={show ? `addr-${active}` : undefined}
        placeholder="Block and street, or 6-digit postal code"
        value={value}
        onChange={(e) => { onChange(e.target.value); setOpen(true) }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKey}
      />
      {show && (
        <ul role="listbox" id="address-list">
          {hits.map((h, i) => (
            <li key={h.address} id={`addr-${i}`} role="option" aria-selected={i === active}
              onMouseDown={(e) => { e.preventDefault(); choose(h) }} onMouseEnter={() => setActive(i)}>
              <span>{titleCase(h.address)}</span>
              <span>{h.postal_code ? `S${h.postal_code}, ` : ''}{titleCase(h.town)}</span>
            </li>
          ))}
        </ul>
      )}
      {open && none && !error && <p className="help" role="status">No HDB block matches this. Try the 6-digit postal code, or the street name on its own.</p>}
    </div>
  )
}
