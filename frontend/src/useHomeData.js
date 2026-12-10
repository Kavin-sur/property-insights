// Example prediction, an example block and the national outlook: shared by the home page and the notes.
import { useEffect, useState } from 'react'
import { getBlock, getExample, getOutlook } from './api'

export function useHomeData() {
  const [ex, setEx] = useState(null)
  const [block, setBlock] = useState(null)
  const [outlook, setOutlook] = useState(null)
  useEffect(() => {
    getExample().then(setEx).catch(() => {})
    getBlock('683297').then(setBlock).catch(() => {})
    getOutlook('baseline').then(setOutlook).catch(() => {})
  }, [])
  return { ex, block, outlook }
}
