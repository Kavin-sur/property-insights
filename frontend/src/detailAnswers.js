// The answers kept in the form: { [category_id]: { option_ids: [], quantity, year_done } }
export function detailsPayload(cats, answers) {
  return cats.flatMap((c) => {
    const a = answers[c.category_id]
    if (!a) return []
    if (c.input_type === 'count') return a.quantity > 0 ? [{ category_id: c.category_id, option_ids: [c.options[0].option_id], quantity: a.quantity, ...(c.life_years && a.year_done ? { year_done: a.year_done } : {}) }] : []
    // keep only answers that are still offered, in case one was retired since the flat was last predicted
    const ids = (a.option_ids || []).filter((id) => c.options.some((o) => o.option_id === id))
    if (!ids.length) return []
    return [{ category_id: c.category_id, option_ids: ids, ...(c.life_years && a.year_done ? { year_done: a.year_done } : {}) }]
  })
}

// A category that has been answered but needs the year the work was done.
export const missingYears = (cats, answers) =>
  cats.filter((c) => c.life_years && detailsPayload([c], answers).length && !answers[c.category_id]?.year_done).map((c) => c.name)
