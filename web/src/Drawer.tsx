import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Check,
  CheckCheck,
  ChevronRight,
  CircleCheck,
  Clock3,
  Copy,
  History,
  KeyRound,
  Package,
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react'
import { active, issues, priorities, stamp, states, statuses, type Advice, type Row } from './model'
import { change, details, full, suggest } from './client'
import './Drawer.css'

type Props = {
  row: Row
  advice?: Advice
  onChange: (r: Row) => void
  onClose: () => void
  token: string
  setToken: (t: string) => void
  notify: (s: string) => void
  initialAdvice: boolean
}

export default function Drawer({
  row,
  advice,
  onChange,
  onClose,
  token,
  setToken,
  notify,
  initialAdvice,
}: Props) {
  const modal = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const draftBox = useRef<HTMLTextAreaElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const keyField = useRef<HTMLInputElement>(null)
  const [item, setItem] = useState(row)
  const [loading, setLoading] = useState(true)
  const [attempt, retry] = useState(0)
  const [loadError, setLoadError] = useState(false)
  const [busy, setBusy] = useState(false)
  const [asking, setAsking] = useState(false)
  const [error, setError] = useState('')
  const [answer, setAnswer] = useState(advice)
  const [draft, setDraft] = useState(advice?.draft ?? '')
  const [copied, setCopied] = useState(false)
  const [note, setNote] = useState('')
  const [resolving, setResolving] = useState(false)
  const [assistant, showAssistant] = useState(initialAdvice && !!advice && active(row))
  const canAct = active(item)
  const locked = busy || asking || (full && (loading || loadError))

  useEffect(() => {
    const el = modal.current!
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    el.showModal()
    return () => {
      el.close()
      document.body.style.overflow = overflow
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setLoadError(false)
    details(row)
      .then((latest) => {
        if (cancelled) return
        setItem((old) => (full ? latest : { ...old, history: latest.history }))
        if (latest.kind !== row.kind) {
          showAssistant(false)
          setAnswer(undefined)
          setDraft('')
        }
      })
      .catch(() => {
        if (!cancelled) setLoadError(true)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [row.id, attempt])

  useEffect(() => {
    if (resolving) input.current?.focus()
  }, [resolving])
  useEffect(() => {
    if (body.current) body.current.scrollTop = 0
  }, [assistant])
  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(false), 2000)
    return () => window.clearTimeout(timer)
  }, [copied])

  function checkToken() {
    if (!full || token.trim()) return true
    setError('Введите ключ оператора.')
    keyField.current?.focus()
    return false
  }
  async function save(state: 'working' | 'closed') {
    if (locked || !checkToken()) return
    setBusy(true)
    setError('')
    try {
      const updated = await change(
        item,
        state,
        state === 'closed' ? note.trim() : item.note,
        token.trim(),
      )
      setItem((old) => ({ ...updated, history: updated.history ?? old.history }))
      onChange(updated)
      notify(state === 'closed' ? 'Инцидент закрыт' : 'Инцидент взят в работу')
      if (state === 'closed') onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Не удалось записать изменения.')
    } finally {
      setBusy(false)
    }
  }
  async function ask() {
    if (locked || !checkToken()) return
    setError('')
    setAsking(true)
    try {
      const result = await suggest(item.id, token.trim())
      setAnswer(result)
      setDraft(result.draft)
      setCopied(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Подсказка временно недоступна.')
    } finally {
      setAsking(false)
    }
  }
  async function copy() {
    setError('')
    try {
      await navigator.clipboard.writeText(draft)
      setCopied(true)
    } catch {
      draftBox.current?.select()
      setError('Текст выделен. Скопируйте его через меню браузера.')
    }
  }
  const showAdvice = assistant && canAct && !!answer
  const trail = [...(item.history ?? [])].reverse()
  return (
    <dialog
      className="drawer"
      ref={modal}
      aria-labelledby="drawer-title"
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) onClose()
      }}
      onClick={(e) => {
        if (
          e.target === e.currentTarget &&
          e.clientX < e.currentTarget.getBoundingClientRect().left &&
          !busy
        )
          onClose()
      }}
    >
      <div className="dr-shell">
        <header className="dr-head">
          <div className="dr-line">
            <span className="dr-number">
              <Package size={18} />
              {item.id}
            </span>
            {item.state && <span className={'dr-tag ' + item.state}>{states[item.state]}</span>}
            <button
              className="dr-x"
              data-testid="close-drawer"
              aria-label="Закрыть карточку"
              disabled={busy}
              onClick={onClose}
            >
              <X size={21} />
            </button>
          </div>
          <h2 id="drawer-title">{item.kind ? issues[item.kind] : statuses[item.status]}</h2>
          <div className="dr-route">
            {item.origin}
            <ChevronRight size={17} />
            {item.dest}
          </div>
        </header>
        <nav className="dr-tabs" aria-label="Карточка отправления">
          <button data-testid="tab-info" aria-pressed={!showAdvice} onClick={() => showAssistant(false)}>
            <History size={17} />
            История
          </button>
          {canAct && answer && (
            <button
              data-testid="tab-advice"
              aria-pressed={showAdvice}
              onClick={() => showAssistant(true)}
            >
              <Sparkles size={17} />
              Помощник
            </button>
          )}
        </nav>
        <div className="dr-body" ref={body}>
          {loadError && (
            <div className="dr-retry" role="alert">
              Не удалось загрузить историю.<button onClick={() => retry((n) => n + 1)}>Повторить</button>
            </div>
          )}
          {!showAdvice || !answer ? (
            <>
              <dl className="dr-summary">
                <div>
                  <dt>Статус отправления</dt>
                  <dd>{statuses[item.status]}</dd>
                </div>
                <div>
                  <dt>{item.kind === 'storage' ? 'Хранение до' : 'Срок доставки'} · МСК</dt>
                  <dd>{stamp(item.due)}</dd>
                </div>
                <div>
                  <dt>Вес</dt>
                  <dd>{item.weight.toLocaleString('ru-RU')} кг</dd>
                </div>
                <div>
                  <dt>Приоритет</dt>
                  <dd>
                    {item.priority ? (
                      <span className={'dr-level ' + item.priority}>{priorities[item.priority]}</span>
                    ) : (
                      'Обычный'
                    )}
                  </dd>
                </div>
              </dl>
              {item.note && (
                <div className="dr-callout dr-note">
                  <h3>
                    <CircleCheck size={17} /> {item.state === 'closed' ? 'Результат' : 'Заметка'}
                  </h3>
                  <p>{item.note}</p>
                </div>
              )}
              {canAct && answer && (
                <div className="dr-callout">
                  <h3>
                    <AlertCircle size={17} />
                    Причина инцидента
                  </h3>
                  <p>{answer.reason}</p>
                  <button className="dr-link" onClick={() => showAssistant(true)}>
                    <Sparkles size={16} />
                    Посмотреть рекомендацию
                  </button>
                </div>
              )}
              <h3 className="dr-timeline-title">
                История отправления{' '}
                <span>
                  <Clock3 size={14} />
                  МСК
                </span>
              </h3>
              {loading ? (
                <p role="status">Загружаем события…</p>
              ) : (
                <ol className="dr-events">
                  {trail.map((scan) => (
                    <li key={scan.id}>
                      <div>
                        <strong>{statuses[scan.status]}</strong>
                        <small>
                          {scan.city}
                          {scan.issue ? ' · ' + issues[scan.issue] : ''}
                        </small>
                      </div>
                      <time dateTime={scan.at}>{stamp(scan.at)}</time>
                    </li>
                  ))}
                </ol>
              )}
            </>
          ) : (
            <>
              <div className="dr-callout">
                <h3>
                  <Sparkles size={17} />
                  {answer.mode === 'ai' ? 'Вариант выбран моделью' : 'Локальные шаблоны'}
                </h3>
                <p>{answer.reason}</p>
              </div>
              <h3>Следующий шаг</h3>
              <p>{answer.action}</p>
              <label className="dr-label" htmlFor="dr-draft">
                Черновик ответа клиенту
              </label>
              <textarea
                id="dr-draft"
                data-testid="draft"
                ref={draftBox}
                rows={5}
                value={draft}
                disabled={asking}
                onChange={(e) => {
                  setCopied(false)
                  setDraft(e.target.value)
                }}
              />
              <div className="dr-tools">
                <button
                  className="dr-btn"
                  data-testid="copy"
                  disabled={!draft.trim() || asking}
                  onClick={copy}
                >
                  {copied ? <Check size={16} /> : <Copy size={16} />}
                  {copied ? 'Скопировано' : 'Скопировать'}
                </button>
                {full && (
                  <button className="dr-btn" disabled={locked} onClick={ask}>
                    <Sparkles size={16} />
                    {asking ? 'Подбираем…' : 'Подобрать вариант'}
                  </button>
                )}
              </div>
              <p className="dr-hint">
                Проверьте текст перед отправкой. Помощник не отправляет сообщения и не меняет статус.
              </p>
            </>
          )}
        </div>
        {canAct && (
          <footer className="dr-foot">
            {full && (
              <label className="dr-key">
                <KeyRound size={16} />
                <input
                  type="password"
                  autoComplete="off"
                  placeholder="Ключ оператора"
                  aria-label="Ключ оператора"
                  value={token}
                  ref={keyField}
                  onChange={(e) => {
                    setToken(e.target.value)
                    setError('')
                  }}
                />
              </label>
            )}
            {error && (
              <div className="dr-error" role="alert">
                {error}
              </div>
            )}
            {resolving ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  if (note.trim()) void save('closed')
                }}
              >
                <label htmlFor="dr-note" className="dr-label">
                  Как решён инцидент?
                </label>
                <textarea
                  data-testid="note"
                  id="dr-note"
                  rows={3}
                  required
                  maxLength={500}
                  value={note}
                  ref={input}
                  placeholder="Запишите результат проверки"
                  onChange={(e) => setNote(e.target.value)}
                />
                <div className="dr-tools">
                  <button
                    className="dr-btn"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setResolving(false)
                      setError('')
                    }}
                  >
                    Отмена
                  </button>
                  <button
                    className="dr-btn dr-primary"
                    type="submit"
                    data-testid="confirm"
                    disabled={locked || !note.trim()}
                  >
                    <CheckCheck size={17} />
                    Подтвердить
                  </button>
                </div>
              </form>
            ) : (
              <div className="dr-actions">
                {item.state === 'open' && (
                  <button
                    className="dr-btn dr-primary"
                    disabled={locked}
                    data-testid="take"
                    onClick={() => save('working')}
                  >
                    <UserCheck size={17} />
                    Взять в работу
                  </button>
                )}
                <button
                  className={'dr-btn' + (item.state === 'working' ? ' dr-primary' : '')}
                  disabled={locked}
                  data-testid="resolve"
                  onClick={() => {
                    setResolving(true)
                    setError('')
                  }}
                >
                  <CircleCheck size={17} />
                  Закрыть инцидент
                </button>
              </div>
            )}
          </footer>
        )}
      </div>
    </dialog>
  )
}
