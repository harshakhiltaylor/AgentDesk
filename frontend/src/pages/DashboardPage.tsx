import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowUp } from 'lucide-react'
import InvestigationProgress from '@/components/InvestigationProgress'
import KnowledgeBasePanel from '@/components/KnowledgeBasePanel'
import ResultsPanel from '@/components/ResultsPanel'
import Sidebar from '@/components/Sidebar'
import Logo from '@/components/site/Logo'
import { getHealth, streamQuery, type Customer, type InvestigationResult } from '@/lib/api'
import { cn } from '@/lib/utils'

const VIEWS = [{ path: '/app', label: 'Console' }, { path: '/app/docs', label: 'Docs' }]
const MAX_LENGTH = 2000   // the API refuses longer questions

export default function DashboardPage() {
  const navigate = useNavigate()
  const onDocs = useLocation().pathname.replace(/\/$/, '') === '/app/docs'
  const [online, setOnline] = useState<boolean | null>(null)
  const [customer, setCustomer] = useState<Customer | null>(null)
  const [query, setQuery] = useState('')
  const [steps, setSteps] = useState<string[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [result, setResult] = useState<InvestigationResult | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)

  useEffect(() => { getHealth().then(() => setOnline(true)).catch(() => setOnline(false)) }, [])

  /** Starts a new conversation, with a question ready to send. */
  const reset = (nextQuery = '', nextCustomer = customer) => {
    setQuery(nextQuery)
    setCustomer(nextCustomer)
    setConversationId(null)
    setSteps([])
    setResult(null)
    setError(null)
    navigate('/app')
    input.current?.focus()
  }

  const canSend = !isLoading && query.trim().length > 0
  const investigate = async () => {
    if (!canSend) return
    const started = Date.now()
    setIsLoading(true)
    setSteps([])
    setResult(null)
    setError(null)
    try {
      const res = await streamQuery(query, customer?.id ?? null, conversationId, agent => setSteps(s => [...s, agent]))
      if (!res.success) throw new Error(res.error ?? 'The question could not be answered. Please try again.')
      setElapsed(Math.round((Date.now() - started) / 100) / 10)
      setResult(res)
      setConversationId(res.conversation_id ?? null)
      setOnline(true)
    } catch (err) {
      const offline = err instanceof TypeError   // fetch could not reach the server
      if (offline) setOnline(false)
      setError(offline ? 'The backend cannot be reached. Start it, then send the question again.'
        : err instanceof Error ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setIsLoading(false)
    }
  }

  const started = isLoading || steps.length > 0

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-line bg-paper/90 backdrop-blur-md">
        <div className="mx-auto grid h-[72px] max-w-[1480px] grid-cols-[1fr_auto] items-center gap-4 px-5 md:grid-cols-[1fr_auto_1fr] lg:px-8">
          <Logo />
          <nav aria-label="Console" className="flex rounded-full p-1 shadow-[inset_0_0_0_1px_var(--color-line)]">
            {VIEWS.map(v => (
              <Link key={v.path} to={v.path} aria-current={onDocs === (v.path === '/app/docs') ? 'page' : undefined}
                className={cn('rounded-full px-4 py-1.5 text-[14px] font-medium transition-colors', onDocs === (v.path === '/app/docs') ? 'bg-ink text-white' : 'hover:bg-wash')}>{v.label}</Link>
            ))}
          </nav>
          <p role="status" className="hidden items-center gap-2 justify-self-end text-[14px] text-mute md:flex">
            <span className={cn('size-2 rounded-full', online === null ? 'bg-line' : online ? 'bg-ok' : 'bg-bad')} />
            {online === null ? 'Connecting' : online ? 'Backend online' : 'Backend offline'}
          </p>
        </div>
      </header>

      {onDocs ? (
        <main className="px-5 py-14 lg:px-8"><KnowledgeBasePanel onAskQuestion={q => reset(q)} /></main>
      ) : (
        <div className="mx-auto grid max-w-[1480px] gap-x-12 gap-y-10 px-5 py-10 lg:grid-cols-[270px_minmax(0,1fr)] lg:px-8">
          <div className="lg:sticky lg:top-[112px] lg:self-start">
            <Sidebar customer={customer} query={query} disabled={isLoading}
              onSelectCustomer={c => reset(query, c)} onSelectScenario={(s, c) => reset(s.query, c)} />
          </div>

          <main className="min-w-0 max-lg:order-first">
            {!started && !error && <h1 className="display mb-8 mt-2 text-[clamp(42px,5.4vw,72px)]">What did they ask?</h1>}

            <form onSubmit={e => { e.preventDefault(); investigate() }}
              className="rounded-[24px] bg-sheet p-3 shadow-[0_0_0_1px_var(--color-line),0_30px_50px_-40px_rgb(40_35_25/.35)] focus-within:shadow-[0_0_0_2px_var(--color-ink)]">
              <label htmlFor="query" className="sr-only">Customer question</label>
              <textarea id="query" ref={input} rows={4} maxLength={MAX_LENGTH} value={query} onChange={e => setQuery(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) investigate() }}
                placeholder={conversationId ? 'Ask a follow-up' : "Paste the customer's question, or pick an example"}
                aria-describedby="query-help"
                className="block w-full resize-none bg-transparent px-3 py-2.5 text-[17px] leading-relaxed outline-none placeholder:text-mute" />
              <div className="flex flex-wrap items-center justify-between gap-3 pl-3">
                <p id="query-help" className="text-[14px] text-mute">
                  {conversationId ? 'Follow-up: it remembers this conversation.' : customer ? `Asking as ${customer.name}` : 'Pick a customer to check their account'}
                </p>
                <div className="ml-auto flex gap-2">
                  {!isLoading && (query || result || error) && (
                    <button type="button" onClick={() => reset()} className="h-11 rounded-full px-5 text-[15px] font-medium hover:bg-wash">Clear</button>
                  )}
                  <button type="submit" disabled={!canSend} className="flex h-11 items-center gap-2 rounded-full bg-ink px-5 text-[15px] font-medium text-white hover:bg-black disabled:bg-wash disabled:text-mute">
                    {isLoading ? 'Investigating' : <>Investigate<ArrowUp size={16} /></>}
                  </button>
                </div>
              </div>
            </form>

            {error && <p role="alert" className="mt-5 rounded-2xl bg-[#fbe9e7] px-5 py-4 text-[15.5px] text-bad">{error}</p>}

            {started && (
              <div className="mt-8 grid gap-x-10 gap-y-9 xl:grid-cols-[minmax(0,1fr)_270px]">
                <div className="min-w-0 xl:col-start-2 xl:row-start-1"><InvestigationProgress isLoading={isLoading} steps={steps} /></div>
                <div className="min-w-0 max-xl:order-first xl:col-start-1 xl:row-start-1">{result ? <ResultsPanel data={result} elapsed={elapsed} />
                  : isLoading && <p className="hidden min-h-[260px] place-items-center rounded-[24px] border border-dashed border-line text-[15px] text-mute xl:grid">The reply will appear here</p>}</div>
              </div>
            )}
          </main>
        </div>
      )}
    </div>
  )
}
