import { useEffect, useState, type ReactNode } from 'react'
import { ArrowRight, Check, Minus, Search } from 'lucide-react'
import { getKnowledge, type Knowledge } from '@/lib/api'

interface KnowledgeBasePanelProps {
  onAskQuestion: (query: string) => void
}

interface Topic {
  id: string
  title: string
  /** What the search looks through, besides the title and questions */
  text: string
  body: ReactNode
  questions: string[]
}

const PLANS = ['starter', 'pro', 'enterprise']
const FEATURE_NAMES: Record<string, string> = { api_access: 'API access', sso: 'Single sign-on' }
const LIMITS = ['api_rate_limit', 'seats_limit']

/** Questions a customer might ask about each documented feature. */
const FEATURE_QUESTIONS: Record<string, string[]> = {
  dark_mode: ['How do I turn on dark mode?'],
  api_access: [
    'Can I use the API on my plan, and how do I get an API key?',
    'The docs say Pro has unlimited API calls, but I am rate limited after 1000 calls a month. Why?',
  ],
  advanced_analytics: ['Where do I find advanced analytics, and is it part of my plan?'],
  sso: ['How do we set up single sign-on for our company?'],
  webhooks: ['How do I set up webhooks, and does my plan include them?'],
}

const featureName = (key: string) =>
  FEATURE_NAMES[key] ?? key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, ' ')
const planNames = (plans: string[]) => plans.map(featureName).join(' and ').replace(/ and (?=.* and )/, ', ')

const cell = 'px-4 py-3 text-center first:text-left first:font-medium'
const prose = 'max-w-[64ch] text-[16px] leading-relaxed text-mute'

function PlanTable({ caption, rows }: { caption: string; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-[20px] bg-sheet shadow-[0_0_0_1px_var(--color-line)]">
      <table className="w-full min-w-[480px] table-fixed text-[15px]">
        <caption className="sr-only">{caption}</caption>
        <thead><tr className="border-b border-line">
          <th className={`${cell} w-[34%]`}><span className="sr-only">Item</span></th>
          {PLANS.map(p => <th key={p} scope="col" className={`${cell} font-medium`}>{featureName(p)}</th>)}
        </tr></thead>
        <tbody>{rows.map((row, i) => (
          <tr key={i} className="border-b border-line last:border-0">{row.map((value, j) => <td key={j} className={cell}>{value}</td>)}</tr>
        ))}</tbody>
      </table>
    </div>
  )
}

const mark = (yes: boolean) => yes
  ? <Check size={17} className="mx-auto text-ok" aria-label="Included" />
  : <Minus size={17} className="mx-auto text-mute/60" aria-label="Not included" />

function buildTopics({ plans, features }: Knowledge): Topic[] {
  const included = Object.keys(plans.enterprise).filter(k => !LIMITS.includes(k))
    .sort((a, b) => PLANS.filter(p => plans[p][b]).length - PLANS.filter(p => plans[p][a]).length)
  const limit = (value: number | null) => value === null ? 'No limit' : value.toLocaleString('en-US')

  return [
    {
      id: 'asking', title: 'Asking a good question',
      text: 'customer date money team wait follow-up',
      body: (
        <ul className={`${prose} flex list-disc flex-col gap-2 pl-5`}>
          <li>Pick the customer first. Without one, the agents can only answer general questions.</li>
          <li>Write it the way the customer would, in full sentences.</li>
          <li>For a late response, say how long they have waited.</li>
          <li>Ask follow-ups in the same conversation. It remembers the last three turns.</li>
        </ul>
      ),
      questions: [],
    },
    {
      id: 'plans', title: 'Features by plan',
      text: included.map(featureName).join(' ') + ' starter pro enterprise upgrade',
      body: <PlanTable caption="Features by plan" rows={included.map(k => [featureName(k), ...PLANS.map(p => mark(Boolean(plans[p][k])))])} />,
      questions: ['Which features would we get if we moved from Starter to Pro?'],
    },
    {
      id: 'limits', title: 'Limits by plan',
      text: 'seats users api calls rate limit response time sla hours',
      body: <PlanTable caption="Limits by plan" rows={[
        ['Seats', ...PLANS.map(p => limit(plans[p].seats_limit))],
        ['API calls a month', ...PLANS.map(p => plans[p].api_access ? limit(plans[p].api_rate_limit) : 'None')],
        ['First response', '72 hours', '24 hours', '4 hours'],
      ]} />,
      questions: ['We have 15 users but our plan shows only 10 seats. What should we do?'],
    },
    ...features.map((doc): Topic => ({
      id: doc.feature, title: doc.name,
      text: `${doc.description} ${doc.setup} ${doc.note ?? ''} ${doc.plans.join(' ')}`,
      body: (
        <div className={`${prose} flex flex-col gap-3`}>
          <p>{doc.description}</p>
          <p><strong className="font-medium text-ink">Set it up:</strong> {doc.setup.replace(/ -> /g, ' › ')}</p>
          <p><strong className="font-medium text-ink">Plans:</strong> {planNames(doc.plans)}</p>
          {doc.note && <p className="rounded-2xl bg-[#fdf0dc] px-5 py-4 text-ink">{doc.note}</p>}
        </div>
      ),
      questions: FEATURE_QUESTIONS[doc.feature] ?? [`How do I set up ${doc.name}?`],
    })),
    {
      id: 'late', title: 'Late responses and credits',
      text: 'sla violation breach penalty credit contract escalate',
      body: <p className={prose}>Each contract sets a response time. Some Enterprise contracts give a credit of 10% of the monthly fee for each day a response is late. The agents check the contract, and a missed response time always goes to a person.</p>,
      questions: ['We have waited 10 days for a response to a critical issue. Was our SLA missed, and what credit do we get?'],
    },
    {
      id: 'person', title: 'When a person takes over',
      text: 'escalation ticket suspended account unknown customer team priority',
      body: <p className={prose}>Three cases always become a ticket for your team: a missed response time, a suspended account, and a customer ID that does not exist. In other cases the Escalation agent decides. The reply includes the ticket number.</p>,
      questions: ['My account is suspended. How do I get it back?'],
    },
  ]
}

export default function KnowledgeBasePanel({ onAskQuestion }: KnowledgeBasePanelProps) {
  const [knowledge, setKnowledge] = useState<Knowledge | null>(null)
  const [failed, setFailed] = useState(false)
  const [search, setSearch] = useState('')

  useEffect(() => { getKnowledge().then(setKnowledge).catch(() => setFailed(true)) }, [])

  const words = search.toLowerCase().split(/\s+/).filter(Boolean)
  const topics = (knowledge ? buildTopics(knowledge) : []).filter(t => {
    const text = `${t.title} ${t.text} ${t.questions.join(' ')}`.toLowerCase()
    return words.every(w => text.includes(w))
  })

  return (
    <div className="mx-auto max-w-[1180px]">
      <h1 className="display text-[clamp(42px,5.4vw,72px)]">Docs</h1>
      <p className="mt-4 max-w-[56ch] text-[17px] leading-relaxed text-mute">
        What the agents know about plans and features. Pick a question to try it in the console.
      </p>

      <div className="relative mt-8 max-w-[560px]">
        <Search aria-hidden size={18} className="pointer-events-none absolute left-4 top-[17px] text-mute" />
        <input type="search" aria-label="Search the docs" placeholder="Search the docs" value={search} onChange={e => setSearch(e.target.value)}
          className="h-[52px] w-full rounded-full bg-sheet pl-11 pr-5 text-[16px] shadow-[inset_0_0_0_1px_var(--color-line)] placeholder:text-mute" />
      </div>

      {failed && <p role="alert" className="mt-8 text-[15.5px] text-bad">The docs could not be loaded. Check that the backend is running, then reload the page.</p>}
      {!failed && !knowledge && <p className="mt-8 text-[15.5px] text-mute">Loading the docs</p>}
      {knowledge && topics.length === 0 && <p role="status" className="mt-8 text-[15.5px] text-mute">Nothing in the docs matches “{search}”. Try a shorter word, such as “seats”.</p>}

      <div className="mt-12 grid gap-x-16 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="Docs topics" className="hidden lg:sticky lg:top-[112px] lg:block lg:self-start">
          {topics.map(t => <a key={t.id} href={`#${t.id}`} className="-ml-3 block rounded-xl px-3 py-2 text-[15px] hover:bg-wash">{t.title}</a>)}
        </nav>
        <div className="flex min-w-0 flex-col gap-14">
          {topics.map(t => (
            <section key={t.id} id={t.id} className="scroll-mt-[104px]">
              <h2 className="mb-4 text-[24px] font-medium tracking-[-.03em]">{t.title}</h2>
              {t.body}
              {t.questions.length > 0 && (
                <ul className="mt-5 flex flex-col items-start gap-2">
                  {t.questions.map(q => (
                    <li key={q}>
                      <button type="button" onClick={() => onAskQuestion(q)} className="flex items-center gap-3 rounded-[20px] px-4 py-2.5 text-left text-[15px] font-medium shadow-[inset_0_0_0_1px_var(--color-line)] hover:bg-wash">
                        {q}<ArrowRight size={15} className="shrink-0" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      </div>
    </div>
  )
}
