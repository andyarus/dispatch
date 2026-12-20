import { useEffect, useState, useRef, type ReactNode } from 'react'
import {
  Activity,
  ArrowRight,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Check,
  Download,
  FileCheck,
  RefreshCw,
  PackageCheck,
  Box,
  Clock,
  RotateCcw,
  X,
} from 'lucide-react'
import {
  active,
  type Row,
  type Query,
  issues,
  states,
  statuses,
  priorities,
  num,
  stamp,
  wait,
  replay,
  replayEvents,
  filterRows,
} from './model'
import { full, request } from './client'
import { Flow, type Go } from './Charts'
type Open = (row: Row, ai?: boolean) => void
function Select({
  title,
  values,
  value,
  onChange,
}: {
  title: string
  values: Record<string, string>
  value?: string
  onChange: (s: string) => void
}) {
  return (
    <span className="pick">
      <select aria-label={title} value={value || ''} onChange={(e) => onChange(e.target.value)}>
        <option value="">{title}</option>
        {value?.includes(',') && <option value={value}>Другие причины</option>}
        {Object.entries(values).map(([k, v]) => (
          <option value={k} key={k}>
            {v}
          </option>
        ))}
      </select>
      <ChevronDown />
    </span>
  )
}
function download(rs: Row[]) {
  const csv = [
    ['Номер', 'Откуда', 'Куда', 'Этап', 'Причина', 'Приоритет', 'Состояние', 'Последнее событие'],
    ...rs.map((r) => [
      r.id,
      r.origin,
      r.dest,
      statuses[r.status],
      r.kind ? issues[r.kind] : '',
      r.priority ? priorities[r.priority] : '',
      r.state ? states[r.state] : '',
      r.at,
    ]),
  ]
    .map((l) => l.join(';'))
    .join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  link.download = 'dispatch.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1500)
}
export function Queue({
  rows,
  go,
  show,
  page,
  q,
}: {
  rows: Row[]
  go: Go
  show: Open
  page: string
  q: Query
}) {
  const brief = page === 'overview',
    issue = page !== 'shipments'
  const filtered = filterRows(rows, issue, brief ? { state: 'active' } : q)
  if (!issue) filtered.sort((a, b) => b.at.localeCompare(a.at))
  const [n, move] = useState(0),
    per = brief ? 6 : 12,
    pages = Math.max(1, Math.ceil(filtered.length / per)),
    idx = Math.min(n, pages - 1)
  const slice = filtered.slice(idx * per, (idx + 1) * per)
  const edit = (p: Query) => {
    move(0)
    go(page, { ...q, ...p })
  }
  return (
    <section className="panel queue">
      {brief ? (
        <div className="spread">
          <h2>Приоритетная очередь</h2>
          <button className="link" onClick={() => go('issues', { state: 'active' })}>
            Все инциденты <ChevronRight size={16} />
          </button>
        </div>
      ) : (
        <div className="filters">
          {issue ? (
            <>
              <Select
                title="Все статусы"
                values={{ active: 'Активные', ...states }}
                value={q.state}
                onChange={(v) => edit({ state: v })}
              />
              <Select
                title="Все приоритеты"
                values={priorities}
                value={q.level}
                onChange={(v) => edit({ level: v })}
              />
              <Select
                title="Все причины"
                values={issues}
                value={q.kind}
                onChange={(v) => edit({ kind: v })}
              />
            </>
          ) : (
            <Select
              title="Все этапы"
              values={{ moving: 'В пути и у курьера', ...statuses }}
              value={q.status}
              onChange={(v) => edit({ status: v })}
            />
          )}
          {Object.values(q).some(Boolean) && (
            <button
              className="link"
              onClick={() => {
                move(0)
                go(page, {})
              }}
            >
              Сбросить
            </button>
          )}
          <button className="outline csv" onClick={() => download(filtered)} disabled={!filtered.length}>
            <Download size={16} /> CSV
          </button>
        </div>
      )}
      <div className={'rows ' + (issue ? '' : 'all')}>
        <div className="tableRow th">
          <span>Отправление</span>
          <span>Маршрут</span>
          <span>{issue ? 'Причина' : 'Этап'}</span>
          <span>{issue ? 'Приоритет' : 'Вес'}</span>
          <span>{issue ? 'Без обновлений' : 'Срок'}</span>
          <span>{issue ? 'Статус' : 'Инцидент'}</span>
          <i />
        </div>
        {slice.map((r) => (
          <button key={r.id} data-testid={'row-' + r.id} className="tableRow" onClick={() => show(r)}>
            <strong>{r.id}</strong>
            <span className="route">
              {r.origin}
              <ArrowRight />
              {r.dest}
            </span>
            <span>{issue ? issues[r.kind!] : statuses[r.status]}</span>
            <span>
              {issue ? (
                <em className={'tag ' + r.priority}>
                  <b />
                  {priorities[r.priority!]}
                </em>
              ) : (
                r.weight.toLocaleString('ru-RU') + ' кг'
              )}
            </span>
            <span className="age">
              <Clock size={14} />
              {issue ? wait(r) : stamp(r.due)}
            </span>
            <span>{r.state ? <em className={'tag ' + r.state}>{states[r.state]}</em> : '—'}</span>
            <ChevronRight size={16} />
          </button>
        ))}
      </div>
      {!slice.length && (
        <div className="empty">
          <Box />
          <h3>Ничего не найдено</h3>
          <p>Попробуйте другой номер или измените фильтры.</p>
          <button className="outline" onClick={() => go(page, {})}>
            Сбросить фильтры
          </button>
        </div>
      )}
      {!brief && filtered.length > 0 && (
        <footer>
          <span>
            {num(idx * per + 1)}–{num(idx * per + slice.length)} из {num(filtered.length)}
          </span>
          <div>
            <button className="outline" aria-label="Назад" disabled={!idx} onClick={() => move(idx - 1)}>
              <ChevronLeft size={16} />
            </button>
            {idx + 1} / {pages}
            <button
              className="outline"
              aria-label="Далее"
              disabled={idx + 1 >= pages}
              onClick={() => move(idx + 1)}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </footer>
      )}
    </section>
  )
}
export function Modal({ children, close }: { children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      className="modal"
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <div>
        <button
          className="iconButton cross"
          aria-label="Закрыть"
          data-testid="close-replay"
          onClick={close}
        >
          <X size={19} />
        </button>
        {children}
      </div>
    </dialog>
  )
}
export function Replay({ close }: { close: () => void }) {
  const [n, advance] = useState(0),
    r = replay(replayEvents.slice(0, n))
  const actions = [
    'Подтвердить вручение',
    'Повторить событие',
    'Принять старый статус',
    'Проверка завершена',
  ]
  return (
    <Modal close={close}>
      <span className="miniLogo">
        <RefreshCw />
      </span>
      <h2>Проверка событий</h2>
      <p>
        Отдельный тест без изменения очереди. Что произойдёт, если после вручения придёт старый статус «В
        пути»?
      </p>
      <div className="replayStatus">
        <span>Статус отправления</span>
        <strong>{statuses[r.status]}</strong>
      </div>
      {['Вручение · 11:45', 'Повтор вручения · 11:45', 'В пути · 06:25'].map((v, i) => (
        <div className={'step ' + (n > i ? 'done' : '')} key={v}>
          <i>{n > i ? <Check size={16} /> : i + 1}</i>
          <span>
            <strong>{v}</strong>
            {n > i && (
              <small>
                {
                  [
                    'Статус изменён, инцидент закрыт',
                    'Дубликат пропущен, повторных действий нет',
                    'Скан добавлен в историю, статус сохранён',
                  ][i]
                }
              </small>
            )}
          </span>
        </div>
      ))}
      <p aria-live="polite">
        В журнале событий — {r.scans}. Повторов — {r.duplicates}. Запоздавших — {r.late}.
      </p>
      <div className="buttons">
        <button className="outline" aria-label="Сначала" onClick={() => advance(0)}>
          <RotateCcw size={17} />
        </button>
        <button
          data-testid="replay"
          className="primary"
          disabled={n >= 3}
          onClick={() => advance(n + 1)}
        >
          {actions[n]}
        </button>
      </div>
    </Modal>
  )
}
export function Analysis({ rows, go }: { rows: Row[]; go: Go }) {
  const all = rows.filter((r) => r.kind),
    queue = all.filter(active),
    outside = rows.length - queue.length
  const cities = Array.from(new Set(rows.map((r) => r.dest)))
    .map((dest) => ({ dest, n: queue.filter((r) => r.dest === dest).length }))
    .sort((a, b) => b.n - a.n)
  return (
    <>
      <section className="panel detail">
        <h2>Ручная проверка</h2>
        <p>
          Базовый сценарий — просмотреть каждое отправление. После отбора оператору остаются только
          активные инциденты.
        </p>
        <div className="compare">
          <span>
            <small>Без фильтра</small>
            {num(rows.length)}
          </span>
          <ArrowRight />
          <span>
            <small>В очереди</small>
            {num(queue.length)}
          </span>
          <span>
            <small>Вне очереди</small>
            {((outside / rows.length) * 100).toLocaleString('ru-RU', { maximumFractionDigits: 2 })}%
          </span>
        </div>
        <div className="bar">
          <i style={{ width: (outside / rows.length) * 100 + '%' }} />
        </div>
        <p>
          Сейчас {num(rows.length - all.length)} отправлений без инцидента и {all.length - queue.length}{' '}
          с закрытой задачей. Доля отражает состав учебной выборки. Экономия времени сотрудников не
          измерялась.
        </p>
        <button className="outline" onClick={() => download(queue)}>
          <Download size={16} /> Выгрузить очередь
        </button>
      </section>
      <div className="charts">
        <Flow rows={rows} />
        <section className="panel detail cities">
          <h2>Инциденты по назначениям</h2>
          {cities.slice(0, 5).map(({ dest, n }) => (
            <div key={dest}>
              <div className="spread">
                {dest}
                <strong>{n}</strong>
              </div>
              <div className="bar">
                <i style={{ width: (n * 100) / (cities[0].n || 1) + '%' }} />
              </div>
            </div>
          ))}
        </section>
      </div>
      <section className="panel detail">
        <h2>Все причины</h2>
        {Object.entries(issues).map(([k, v]) => (
          <button
            className="lineItem"
            key={k}
            onClick={() => go('issues', { kind: k, state: 'active' })}
          >
            {v}
            <strong>{queue.filter((r) => r.kind === k).length}</strong>
            <ChevronRight size={16} />
          </button>
        ))}
      </section>
    </>
  )
}
export function Health({ rows, simulate }: { rows: Row[]; simulate: () => void }) {
  const [msg, update] = useState(''),
    [rev, check] = useState(0)
  useEffect(() => {
    let alive = true
    update('Проверка…')
    ;(async () => {
      const start = performance.now()
      try {
        const detail = full
          ? await request<{ database: string; shipments: number }>('/api/health')
          : null
        const n = detail ? detail.shipments : (await request<{ rows: Row[] }>('/demo.json')).rows.length
        if (alive)
          update(
            (detail ? detail.database : 'Снимок') +
              ' · ' +
              num(n) +
              ' строк · ' +
              Math.round(performance.now() - start) +
              ' мс',
          )
      } catch {
        if (alive) update('Источник недоступен')
      }
    })()
    return () => {
      alive = false
    }
  }, [rev])
  const unique = new Set(rows.map((r) => r.id)).size
  return (
    <section className="panel detail">
      <div className="spread">
        <h2>Проверка данных</h2>
        <button className="outline" onClick={() => check(rev + 1)}>
          <RefreshCw size={16} /> Проверить
        </button>
      </div>
      <p>
        Время запроса измеряется в этом браузере.{' '}
        {full
          ? 'Данные поступают от FastAPI.'
          : 'В демо используется статическая выгрузка без подключённого сервера.'}
      </p>
      {[
        [Activity, 'Источник данных', msg],
        [Box, 'Уникальные номера', num(unique) + ' из ' + num(rows.length)],
        [
          FileCheck,
          'Закрыто без пояснения',
          String(rows.filter((r) => r.state === 'closed' && !r.note).length),
        ],
        [
          PackageCheck,
          'Вручено с активной задачей',
          String(rows.filter((r) => active(r) && r.status === 'delivered').length),
        ],
      ].map(([I, title, v]) => (
        <div className="lineItem" key={String(title)}>
          <I size={18} />
          {String(title)}
          <strong>{String(v)}</strong>
        </div>
      ))}
      <p>Воспроизведите повтор и запоздалую отметку в изолированном сценарии.</p>
      <button className="primary" onClick={simulate}>
        Проверить события
      </button>
      {full && (
        <p>
          <a href="/metrics" target="_blank" rel="noreferrer">
            Метрики Prometheus
          </a>
        </p>
      )}
    </section>
  )
}
