// Whole lists. The server sends at most 100 rows at a time and sorts by date only, so
// sorting by severity and searching happen here. One request at a time: the server
// uses a single small database, and several at once from every screen can block it.
import type { HandoffEntry, HandoffStatus, Page, Patient } from '../types'
import { api } from './client'

const PAGE = 100
const MAX_ROWS = 1000

export interface WholeList<T> {
  items: T[]
  /** False if there are more rows than are loaded here. */
  complete: boolean
}

async function all<T extends { id: string }>(
  page: (offset: number) => Promise<Page<T>>,
): Promise<WholeList<T>> {
  // By id: a row added meanwhile can shift another one onto the next page.
  const found = new Map<string, T>()
  for (let offset = 0; offset < MAX_ROWS; ) {
    const { items, total } = await page(offset)
    for (const item of items) found.set(item.id, item)
    offset += items.length
    if (items.length === 0 || offset >= total) return { items: [...found.values()], complete: true }
  }
  return { items: [...found.values()], complete: false }
}

export const allHandoffs = (status?: HandoffStatus) =>
  all<HandoffEntry>((offset) => api.listHandoffs({ status, limit: PAGE, offset }))

export const allPatients = () =>
  all<Patient>((offset) => api.listPatients({ limit: PAGE, offset }))
