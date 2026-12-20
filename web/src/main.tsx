import { createRoot } from 'react-dom/client'
import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Activity,
  BarChart3,
  Boxes,
  CalendarDays,
  CircleHelp,
  LayoutGrid,
  Menu,
  Search,
  TriangleAlert,
  X,
  Sparkles,
  ChevronsRight,
  FlaskConical,
  RotateCcw,
  RefreshCw,
  CheckCircle2,
  ChevronRight,
} from 'lucide-react'
import { fetchSnapshot, full, reset } from './client'
import { filterRows, type Query, type Row, type Snapshot } from './model'
import { Cards, Flow, Reasons } from './Charts'
import { Queue, Modal, Replay, Analysis, Health } from './Panels'
import Drawer from './Drawer'
import './style.css'

const nav = [
  ['overview', 'Обзор', LayoutGrid],
  ['shipments', 'Отправления', Boxes],
  ['issues', 'Инциденты', TriangleAlert],
  ['analytics', 'Аналитика', BarChart3],
  ['health', 'Мониторинг', Activity],
] as const
function App() {
  const [page, setPage] = useState('overview'),
    [query, querySet] = useState<Query>({}),
    [search, find] = useState('')
  const [snap, update] = useState<Snapshot>(),
    [error, setError] = useState(false),
    [menu, toggle] = useState(false),
    [popup, setPop] = useState('')
  const [selected, select] = useState(''),
    [ai, talk] = useState(false),
    [token, key] = useState(''),
    [toast, msg] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const load = useCallback(() => {
    setError(false)
    fetchSnapshot()
      .then(update)
      .catch(() => setError(true))
  }, [])
  useEffect(() => {
    load()
  }, [load])
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => msg(''), 3100)
      return () => clearTimeout(t)
    }
  }, [toast])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') toggle(false)
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        field.current?.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  const go = useCallback((p: string, q: Query = {}) => {
    setPage(p)
    querySet(q)
    find(q.q || '')
    toggle(false)
    setPop('')
    select('')
    window.scrollTo(0, 0)
  }, [])
  const open = (r: Row, a = false) => {
    select(r.id)
    talk(a)
    toggle(false)
    setPop('')
  }
  const pop = (s = '') => {
    toggle(false)
    setPop(s)
  }
  const simulate = () => pop('sim')
  if (!snap || error)
    return (
      <div className="loading">
        <img width="54" src="/mark.svg" alt="" />
        <h2>{error ? 'Не удалось открыть данные' : 'Загружаем смену…'}</h2>
        {error && (
          <button className="outline" onClick={load}>
            Повторить
          </button>
        )}
      </div>
    )
  const rows = snap.rows,
    queue = filterRows(rows, true, { state: 'active' }),
    picked = rows.find((x) => x.id === selected)
  const count = queue.length
  const edit = (row: Row) =>
    update((old) => old && { ...old, rows: old.rows.map((r) => (r.id === row.id ? row : r)) })
  const head = page === 'overview' ? 'Обзор смены' : nav.find(([p]) => p === page)?.[1]
  return (
    <div className="layout">
      {menu && <button aria-label="Скрыть меню" className="veil" onClick={() => toggle(false)} />}
      <aside className={'sidebar ' + (menu ? 'shown' : '')}>
        <button onClick={() => go('overview')} className="brand">
          <img src="/mark.svg" alt="" />
          Dispatch
        </button>
        <nav aria-label="Основное меню">
          <small>Рабочее место</small>
          {nav.map(([p, label, I], i) => (
            <div key={p}>
              {i === 3 && <small>Контроль</small>}
              <button
                className={page === p ? 'chosen' : ''}
                data-testid={'nav-' + p}
                onClick={() => go(p, p === 'issues' ? { state: 'active' } : {})}
              >
                <I />
                {label}
                {p === 'issues' && <em>{count}</em>}
              </button>
            </div>
          ))}
          <button disabled={!count} onClick={() => open(queue[0], true)}>
            <Sparkles />
            Помощник
          </button>
        </nav>
        <div className="sideBottom">
          <button className="guide" onClick={() => pop('help')}>
            <CircleHelp />
            Как пользоваться
          </button>
          <button className="user" onClick={() => pop('settings')}>
            <i>АК</i>
            <span>
              Анна Крылова<small>Оператор</small>
            </span>
            <ChevronsRight size={15} />
          </button>
        </div>
      </aside>
      <div className="right">
        <header className="topbar">
          <button
            data-testid="menu"
            className="iconButton mobile"
            aria-label="Меню"
            onClick={() => toggle(!menu)}
          >
            <Menu size={23} />
          </button>
          <form
            className="search"
            onSubmit={(e) => {
              e.preventDefault()
              go('shipments', { q: search.trim() })
              field.current?.blur()
            }}
          >
            <Search size={19} />
            <input
              ref={field}
              aria-label="Найти отправление"
              data-testid="search"
              placeholder="Поиск по номеру или городу"
              value={search}
              onChange={(e) => find(e.target.value)}
            />
            {search ? (
              <button
                aria-label="Очистить поиск"
                type="button"
                onClick={() => {
                  find('')
                  if (query.q) go(page, { ...query, q: '' })
                }}
              >
                <X size={16} />
              </button>
            ) : (
              <kbd>Ctrl K</kbd>
            )}
          </form>
          <div className="headerMeta">
            <CalendarDays size={16} />
            <span>20 декабря 2026</span>
            <em />
            12:00 МСК
          </div>
          <button className="mode" onClick={() => pop('settings')}>
            <b />
            {full ? 'Сервер' : 'Демо'}
          </button>
        </header>
        <main>
          <div className="titlebar">
            <h1>{head}</h1>
            {page === 'overview' ? (
              <button data-testid="simulate" className="primary" onClick={simulate}>
                <FlaskConical size={17} />
                Симулятор<span> событий</span>
              </button>
            ) : (
              <button
                className="outline reload"
                onClick={() => {
                  load()
                  msg('Повторная загрузка данных')
                }}
              >
                <RefreshCw size={15} />
                <span>Обновить</span>
              </button>
            )}
          </div>
          {page === 'overview' && (
            <>
              <Cards rows={rows} go={go} />
              <div className="charts">
                <Flow rows={rows} />
                <Reasons rows={rows} go={go} />
              </div>
            </>
          )}
          {['overview', 'issues', 'shipments'].includes(page) && (
            <Queue
              key={page + '|' + JSON.stringify(query)}
              rows={rows}
              go={go}
              page={page}
              q={query}
              show={open}
            />
          )}
          {page === 'analytics' && <Analysis rows={rows} go={go} />}
          {page === 'health' && <Health rows={rows} simulate={simulate} />}
          <div className="foot">
            Синтетические данные · 20 декабря 2026, 12:00 МСК
            <button onClick={() => pop('settings')}>{full ? 'Подключение' : 'Управление демо'}</button>
          </div>
        </main>
      </div>
      {popup === 'sim' && <Replay close={() => pop()} />}
      {popup === 'help' && (
        <Modal close={() => pop()}>
          <span className="miniLogo">
            <CircleHelp />
          </span>
          <h2>Как разобрать инцидент</h2>
          <p>
            Откройте первое отправление в очереди. Изучите историю сканирований и возьмите задачу в
            работу.
          </p>
          <p>
            Во вкладке «Помощник» проверьте причину и черновик для клиента. Ответ можно отредактировать и
            скопировать. Сообщения из демо не отправляются.
          </p>
          <p>
            Зафиксируйте результат при закрытии. На экране «Аналитика» проверьте, как изменилась очередь.
          </p>
          <button className="primary" disabled={!count} onClick={() => open(queue[0])}>
            Открыть инцидент
          </button>
        </Modal>
      )}
      {popup === 'settings' && (
        <Modal close={() => pop()}>
          <span className="miniLogo">
            <Boxes />
          </span>
          <h2>{full ? 'Подключение к API' : 'Демонстрационная смена'}</h2>
          <p>
            Анна Крылова — вымышленный оператор. Все данные учебные. Время на стенде зафиксировано на
            12:00 МСК 20 декабря 2026 года.
          </p>
          {full ? (
            <>
              <p>
                Сервер хранит изменения. Для работы с задачами введите ключ оператора. Ключ остаётся в
                памяти до перезагрузки.
              </p>
              <input
                type="password"
                aria-label="Ключ оператора"
                placeholder="Ключ оператора"
                value={token}
                onChange={(e) => key(e.target.value)}
              />
              <button className="primary" onClick={() => pop()}>
                Готово
              </button>
            </>
          ) : (
            <>
              <p>
                Изменения остаются в этом браузере. Помощник использует готовые локальные подсказки. Не
                вводите персональные данные.
              </p>
              <button className="outline" onClick={() => pop('reset')}>
                <RotateCcw size={17} />
                Сбросить мои изменения
              </button>
            </>
          )}
          <button className="lineItem" onClick={() => pop('help')}>
            Как пользоваться
            <ChevronRight size={17} />
          </button>
        </Modal>
      )}
      {popup === 'reset' && (
        <Modal close={() => pop()}>
          <h2>Начать смену заново?</h2>
          <p>Будут удалены только статусы и заметки, сохранённые в этом браузере для учебной смены.</p>
          <div className="buttons">
            <button className="outline" onClick={() => pop()}>
              Отмена
            </button>
            <button
              className="primary"
              onClick={() => {
                reset()
                load()
                go('overview')
                msg('Смена восстановлена')
              }}
            >
              Сбросить
            </button>
          </div>
        </Modal>
      )}
      {picked && (
        <Drawer
          key={picked.id}
          row={picked}
          advice={picked.kind ? snap.advice[picked.kind] : undefined}
          onChange={edit}
          onClose={() => select('')}
          token={token}
          setToken={key}
          notify={msg}
          initialAdvice={ai}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          <CheckCircle2 size={17} />
          {toast}
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
