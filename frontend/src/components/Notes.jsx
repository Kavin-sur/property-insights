import { buildNotes } from '../notes'
import { NoteArt } from './art'
import { useHomeData } from '../useHomeData'

function Body({ blocks }) {
  return blocks.map(([kind, content], i) => {
    if (kind === 'h') return <h2 key={i} className="n-h2">{content}</h2>
    if (kind === 'table') {
      const [head, ...rows] = content
      return (
        <table key={i} className="tbl n-tbl">
          <thead><tr>{head.map((c, j) => <th key={c} className={j ? 'r' : ''}>{c}</th>)}</tr></thead>
          <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c, j) => <td key={j} className={j ? 'r' : ''}>{c}</td>)}</tr>)}</tbody>
        </table>
      )
    }
    return <p key={i}>{content}</p>
  })
}

export default function Notes({ id }) {
  const data = useHomeData()
  const NOTES = buildNotes(data.ex)
  const note = id && NOTES.find((n) => n.id === id)
  if (note) {
    const rest = NOTES.filter((n) => n.id !== note.id)
    return (
      <article className="h-wrap n-article">
        <a className="h-link back" href="#/notes">All notes</a>
        <p className="h-meta">{note.date}, {note.minutes} min read</p>
        <h1 className="n-h1">{note.title}</h1>
        <p className="n-lede">{note.summary}</p>
        <div className={`n-art field-${note.field}`}><div className="h-frame"><div className="h-card"><NoteArt note={note} {...data} /></div></div></div>
        <div className="n-body"><Body blocks={note.body} /></div>
        <aside className="n-more">
          <p className="h-cap">More notes</p>
          {rest.map((n) => <a key={n.id} href={`#/notes/${n.id}`}><b>{n.title}</b><span>{n.summary}</span></a>)}
        </aside>
      </article>
    )
  }
  return (
    <section className="h-wrap n-index">
      <h1 className="n-h1">Notes on the method</h1>
      <p className="n-lede">How the predictions are made and tested, written for anyone deciding how much to trust them.</p>
      <div className="n-list">
        {NOTES.map((n) => (
          <a key={n.id} className="h-other" href={`#/notes/${n.id}`}>
            <div className={`h-oimg field-${n.field}`}><div className="h-frame"><div className="h-card"><NoteArt note={n} {...data} /></div></div></div>
            <div><p className="h-meta">{n.date}, {n.minutes} min read</p><h3>{n.title}</h3><p>{n.summary}</p></div>
          </a>
        ))}
      </div>
    </section>
  )
}
