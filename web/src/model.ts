export const issues = {
  stuck: 'Задержка на сортировке',
  overdue: 'Срок доставки нарушен',
  mismatch: 'Ошибка маршрута',
  storage: 'Истекает срок хранения',
  failed: 'Неудачное вручение',
  address: 'Ошибка в адресе',
  missing: 'Нет сканирования',
  damage: 'Повреждение упаковки',
}
export const statuses = {
  created: 'Создано',
  sorting: 'На сортировке',
  transit: 'В пути',
  pickup: 'В пункте выдачи',
  courier: 'У курьера',
  failed: 'Не вручено',
  delivered: 'Вручено',
}
export const states = { open: 'Новый', working: 'В работе', closed: 'Закрыт' }
export const priorities = { high: 'Высокий', medium: 'Средний', low: 'Низкий' }
export type Kind = keyof typeof issues
export type Stage = keyof typeof statuses
export type Incident = keyof typeof states
export type Level = keyof typeof priorities
export type Advice = { reason: string; action: string; draft: string; mode?: 'local' | 'ai' }
export type Scan = { id: string; at: string; status: Stage; city: string; issue?: Kind }
export type Row = {
  id: string
  origin: string
  dest: string
  status: Stage
  kind: Kind | null
  priority: Level | null
  state: Incident | null
  at: string
  due: string
  created: string
  weight: number
  note: string
  history?: Scan[]
  revision?: number
}
export type Snapshot = { rows: Row[]; advice: Record<Kind, Advice> }
export const active = (x: Row) => x.state === 'working' || x.state === 'open'
export const moving = (x: Row) => x.status === 'courier' || x.status === 'transit'
export const clock = Date.parse('2026-12-20T12:00:00+03:00')
export const num = (n: number) => n.toLocaleString('ru-RU').replace(/^(\d)(\d{3})$/, '$1 $2')
const md = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'short',
  timeZone: 'Europe/Moscow',
})
const tm = new Intl.DateTimeFormat('ru-RU', {
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Moscow',
})
export const stamp = (d: string) =>
  md.format(Date.parse(d)).replace('.', '') + ', ' + tm.format(Date.parse(d))
export const wait = (r: Row) => {
  const m = Math.max(0, Math.floor((clock - Date.parse(r.at)) / 60000))
  return (m >= 60 ? Math.floor(m / 60) + ' ч ' : '') + (m % 60) + ' мин'
}
export type Query = { q?: string; level?: string; kind?: string; state?: string; status?: string }
const order = { open: 0, working: 1, closed: 2 }
const rank = { high: 0, medium: 1, low: 2 }
export function filterRows(rows: Row[], incident: boolean, f: Query) {
  const term = f.q?.trim().toLowerCase()
  const out = rows.filter(
    (r) =>
      (!incident || !!r.kind) &&
      (!term || [r.id, r.origin, r.dest].some((v) => v.toLowerCase().includes(term))) &&
      (!f.level || r.priority === f.level) &&
      (!f.kind || f.kind.split(',').includes(r.kind || '-')) &&
      (!f.state || (f.state === 'active' ? active(r) : r.state === f.state)) &&
      (!f.status || (f.status === 'moving' ? moving(r) : f.status === r.status)),
  )
  if (incident)
    out.sort((a, b) => order[a.state!] - order[b.state!] || rank[a.priority!] - rank[b.priority!])
  return out
}
export function histogram(rows: Row[], key: 'at' | 'created', hours: number, n: number) {
  const period = hours * 3600000,
    bins = Array<number>(n).fill(0)
  for (const r of rows) {
    const dt = clock - Date.parse(r[key])
    if (dt >= 0 && dt < period) bins[n - 1 - Math.floor((dt * n) / period)]++
  }
  return bins
}
export const replayEvents: Scan[] = [
  { id: 'ev-12', status: 'delivered', city: 'Иркутск', at: '2026-12-20T11:45:00+03:00' },
  { id: 'ev-12', status: 'delivered', city: 'Иркутск', at: '2026-12-20T11:45:00+03:00' },
  { id: 'ev-11', status: 'transit', city: 'Красноярск', at: '2026-12-20T06:25:00+03:00' },
]
export function replay(events: Scan[]) {
  const seen = new Map<string, Scan>()
  let status: Stage = 'transit',
    at = 0,
    duplicates = 0,
    late = 0
  for (const s of events) {
    const previous = seen.get(s.id)
    if (previous) {
      if (
        previous.at !== s.at ||
        previous.city !== s.city ||
        previous.status !== s.status ||
        previous.issue !== s.issue
      )
        throw Error('Конфликт идентификаторов')
      duplicates++
      continue
    }
    seen.set(s.id, s)
    if (status === 'delivered' || (Date.parse(s.at) < at && s.status !== 'delivered')) {
      late++
      continue
    }
    status = s.status
    at = Date.parse(s.at)
  }
  return { status, scans: seen.size, duplicates, late }
}
