// The fixed examples visitors may see (one flat, one block near a new MRT station, the national outlook), from one
// public request. Shared by the landing page, the features page and the notes.
import { useEffect, useState } from 'react'
import { getExample } from './api'

let cache = null

export function useHomeData() {
  const [ex, setEx] = useState(cache)
  useEffect(() => {
    if (cache) return
    getExample().then((e) => { cache = e; setEx(e) }).catch(() => {})
  }, [])
  return { ex, block: ex?.example_block || null, outlook: ex?.outlook || null }
}
