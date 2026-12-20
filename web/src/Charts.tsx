import { useMemo, useState } from 'react'
import { ChevronDown, Package, Truck, PackageCheck, TriangleAlert } from 'lucide-react'
import { clock, num, type Row, type Kind, type Query, issues, active, moving, histogram } from './model'

export type Go = (page: string, query?: Query) => void
const colors = ['#6554eb', '#ff9762', '#3599ee', '#21b79f', '#b9bdd6']
function curve(points: number[], w = 100, h = 38, max = Math.max(...points, 1)) {
  const step = w / (points.length - 1)
  const y = (n: number) => h * (1 - n / max)
  return points
    .map((v, i) =>
      i
        ? 'C' +
          (i - 0.54) * step +
          ' ' +
          y(points[i - 1]) +
          ' ' +
          (i - 0.46) * step +
          ' ' +
          y(v) +
          ' ' +
          i * step +
          ' ' +
          y(v)
        : 'M0 ' + y(v),
    )
    .join(' ')
}
export function Cards({ rows, go }: { rows: Row[]; go: Go }) {
  const cards = useMemo(
    () =>
      [
        {
          name: 'Всего отправлений',
          icon: Package,
          rows,
          field: 'created',
          color: '#6751ed',
          on: () => go('shipments'),
        },
        {
          name: 'В пути',
          icon: Truck,
          rows: rows.filter(moving),
          field: 'at',
          color: '#3385ed',
          on: () => go('shipments', { status: 'moving' }),
        },
        {
          name: 'Вручено',
          icon: PackageCheck,
          rows: rows.filter((r) => r.status === 'delivered'),
          field: 'at',
          color: '#12a482',
          on: () => go('shipments', { status: 'delivered' }),
        },
        {
          name: 'Активные инциденты',
          icon: TriangleAlert,
          rows: rows.filter(active),
          field: 'at',
          color: '#f0783a',
          on: () => go('issues', { state: 'active' }),
        },
      ] as const,
    [rows, go],
  )
  return (
    <div className="cards">
      {cards.map(({ icon: Icon, name, rows: items, field, color, on }, idx) => {
        const path = curve(histogram(items, field, 24, 16), 104, 34)
        return (
          <button key={name} className="panel metric" onClick={on}>
            <span>
              <i style={{ background: color + '14', color }}>
                <Icon size={18} />
              </i>
              {name}
            </span>
            <div>
              <strong>{num(items.length)}</strong>
              <svg
                role="img"
                aria-label="По времени создания или последней отметки за сутки"
                width="104"
                height="40"
                viewBox="0 -2 104 40"
              >
                <defs>
                  <linearGradient id={'s' + idx} x2="0" y2="1">
                    <stop stopColor={color} stopOpacity=".22" />
                    <stop offset="1" stopColor={color} stopOpacity="0" />
                  </linearGradient>
                </defs>
                <path d={path + ' L104 39 H0 Z'} fill={'url(#s' + idx + ')'} />
                <path d={path} fill="none" stroke={color} strokeWidth="2.15" />
              </svg>
            </div>
          </button>
        )
      })}
    </div>
  )
}
const lab = (s: number, day: boolean) =>
  new Intl.DateTimeFormat(
    'ru-RU',
    day
      ? { day: 'numeric', month: 'short', timeZone: 'Europe/Moscow' }
      : { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Moscow' },
  )
    .format(s)
    .replace('.', '')
export function Flow({ rows }: { rows: Row[] }) {
  const [period, setPeriod] = useState(24),
    [hover, pick] = useState<number | null>(null)
  const day = period > 24,
    n = day ? 14 : 24,
    step = (period * 3600000) / n
  const data = useMemo(
    () => [
      histogram(rows, 'created', period, n),
      histogram(
        rows.filter((r) => r.status === 'delivered'),
        'at',
        period,
        n,
      ),
    ],
    [period, rows, n],
  )
  const unit = day ? 100 : 25,
    max = Math.max(unit * 4, Math.ceil(Math.max(...data.flat()) / 4 / unit) * 4 * unit)
  const labels = ['Принято', 'Вручено'],
    lines = ['#6752ec', '#19b598']
  const i = hover === null ? null : Math.min(n - 1, hover)
  return (
    <section className="panel flow">
      <div className="spread">
        <h2>Движение отправлений</h2>
        <span className="pick">
          <select
            aria-label="Интервал графика"
            value={period}
            onChange={(e) => {
              pick(null)
              setPeriod(+e.target.value)
            }}
          >
            <option value={24}>24 часа</option>
            <option value={168}>7 дней</option>
          </select>
          <ChevronDown />
        </span>
      </div>
      <div className="legend">
        {labels.map((l, i) => (
          <span key={l}>
            <b style={{ background: lines[i] }} />
            {l}
          </span>
        ))}
      </div>
      <div
        className="plot"
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect()
          pick(Math.max(0, Math.round(((e.clientX - b.left) * (n - 1)) / b.width)))
        }}
        onPointerLeave={() => pick(null)}
      >
        {[0, 1, 2, 3, 4].map((k) => (
          <span key={k} className="grid" style={{ top: 25 * k + '%' }}>
            <em>{num(max * (1 - k / 4))}</em>
          </span>
        ))}
        <svg
          viewBox="0 0 540 160"
          preserveAspectRatio="none"
          aria-label="Динамика приёма и вручения"
          role="img"
        >
          {data.map((ys, k) => {
            const d = curve(ys, 540, 160, max)
            return (
              <g key={k}>
                <defs>
                  <linearGradient id={'a' + k} x2="0" y2="1">
                    <stop stopColor={lines[k]} stopOpacity=".18" />
                    <stop offset="1" stopColor={lines[k]} stopOpacity=".015" />
                  </linearGradient>
                </defs>
                <path d={d + ' L540 160 H0 Z'} fill={'url(#a' + k + ')'} />
                <path
                  d={d}
                  stroke={lines[k]}
                  strokeWidth="2.6"
                  vectorEffect="non-scaling-stroke"
                  fill="none"
                  strokeLinecap="round"
                />
              </g>
            )
          })}
        </svg>
        <div className="xaxis">
          {Array.from({ length: day ? 7 : 6 }, (_, j) => {
            const k = Math.round((j * (n - 1)) / (day ? 6 : 5))
            return <span key={j}>{lab(clock - step * (n - 1 - k), day)}</span>
          })}
        </div>
        {i !== null && (
          <div className="marker" style={{ left: (i * 100) / (n - 1) + '%' }}>
            {data.map((ys, k) => (
              <b key={k} style={{ top: (1 - ys[i] / max) * 100 + '%', background: lines[k] }} />
            ))}
            <div style={i > n / 2 ? { right: 9 } : { left: 9 }}>
              <strong>
                {lab(clock - step * (n - 1 - i), true)} · {lab(clock - step * (n - 1 - i), false)}
              </strong>
              {labels.map((l, k) => (
                <span key={l}>
                  {l} <b>{data[k][i]}</b>
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
const short: Record<string, string> = {
  stuck: 'Сортировка',
  overdue: 'Просрочка',
  storage: 'Срок хранения',
  failed: 'Не вручено',
  missing: 'Нет скана',
  address: 'Адрес',
  damage: 'Упаковка',
  mismatch: 'Маршрут',
}
export function Reasons({ rows, go }: { rows: Row[]; go: Go }) {
  const list = rows.filter(active)
  const kinds = (Object.keys(issues) as Kind[])
    .map((k) => ({ k, v: list.filter((r) => r.kind === k).length }))
    .sort((a, b) => b.v - a.v)
  const items = [...kinds.slice(0, 4), { k: 'rest', v: kinds.slice(4).reduce((n, r) => n + r.v, 0) }]
  let prev = 0
  return (
    <section className="panel reasons">
      <h2>Причины инцидентов</h2>
      <div className="donutBody">
        <button
          className="ring"
          onClick={() => go('issues', { state: 'active' })}
          aria-label="Открыть активные инциденты"
        >
          <svg viewBox="0 0 120 120">
            <circle r="51" cx="60" cy="60" fill="none" stroke="#f3f5fa" strokeWidth="15" />
            {items.map(({ k, v }, idx) => {
              const length = (100 * v) / (list.length || 1),
                start = prev
              prev += length
              return (
                <circle
                  key={k}
                  cx="60"
                  cy="60"
                  r="51"
                  strokeWidth="15"
                  fill="none"
                  stroke={colors[idx]}
                  pathLength="100"
                  strokeDasharray={Math.max(0, length - 0.52) + ' 100'}
                  strokeDashoffset={-start}
                  transform="rotate(-90 60 60)"
                />
              )
            })}
          </svg>
          <span>
            <strong>{list.length}</strong>активных
          </span>
        </button>
        <div className="pieLegend">
          {items.map(({ k, v }, idx) => (
            <button
              key={k}
              onClick={() =>
                go('issues', {
                  kind:
                    k === 'rest'
                      ? kinds
                          .slice(4)
                          .map((x) => x.k)
                          .join(',')
                      : k,
                  state: 'active',
                })
              }
            >
              <b style={{ background: colors[idx] }} />
              {short[k] || 'Другие'}
              <strong>{v}</strong>
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
