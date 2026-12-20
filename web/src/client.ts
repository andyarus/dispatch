import { active, type Advice, type Row, type Scan, type Snapshot } from './model'
export const full = import.meta.env.VITE_FULL === '1'
const cacheKey = 'dispatch:v1.0:20261220'
let historyCache: Promise<Record<string, Scan[]>> | undefined
export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, signal: AbortSignal.timeout(20000) })
  if (!response.ok)
    throw Error(
      [401, 403].includes(response.status)
        ? 'Проверьте ключ оператора'
        : response.status === 409
          ? 'Запись уже изменилась. Обновите данные.'
          : 'Не удалось получить данные (' + response.status + ')',
    )
  return response.json()
}
type Changes = Record<string, Pick<Row, 'note' | 'state'>>
function changes(): Changes {
  try {
    return JSON.parse(localStorage.getItem(cacheKey) || '{}') ?? {}
  } catch {
    return {}
  }
}
export async function fetchSnapshot(): Promise<Snapshot> {
  const data = await request<Snapshot>(full ? '/api/snapshot' : '/demo.json')
  if (!full) {
    const edits = changes()
    for (const row of data.rows) {
      const e = edits[row.id]
      if (
        e &&
        active(row) &&
        ['working', 'closed'].includes(e.state || '') &&
        typeof e.note === 'string'
      ) {
        row.state = e.state
        row.note = e.note
      }
    }
  }
  return data
}
export function reset() {
  localStorage.removeItem(cacheKey)
}
const path = (id: string) => '/api/shipments/' + encodeURIComponent(id)
export async function details(row: Row): Promise<Row> {
  if (full) return request<Row>(path(row.id))
  historyCache ??= request<Record<string, Scan[]>>('/history.json').catch((e) => {
    historyCache = undefined
    throw e
  })
  return { ...row, history: (await historyCache)[row.id] }
}
const headers = (token: string) => ({
  Authorization: 'Bearer ' + token,
  'Content-Type': 'application/json',
})
export async function change(
  row: Row,
  state: 'working' | 'closed',
  note: string,
  token: string,
): Promise<Row> {
  if (full)
    return request<Row>(path(row.id) + '/action', {
      method: 'POST',
      body: JSON.stringify({ state, note, expected_revision: row.revision ?? 0 }),
      headers: headers(token),
    })
  if (
    !active(row) ||
    (state === 'working' && row.state !== 'open') ||
    (state === 'closed' && !note.trim())
  )
    throw Error('Недопустимое действие')
  const edits = changes()
  edits[row.id] = { state, note }
  try {
    localStorage.setItem(cacheKey, JSON.stringify(edits))
  } catch {
    throw Error('Разрешите сохранение данных в браузере')
  }
  return { ...row, state, note }
}
export const suggest = (id: string, token: string) =>
  request<Advice>(path(id) + '/advice', { method: 'POST', headers: headers(token) })
