import { useState, type ReactNode } from 'react'
import { Check, ChevronDown, Copy } from 'lucide-react'
import AgentChip from './AgentChip'
import FailureNotice from './FailureNotice'
import ReplyText from './ReplyText'
import { agentFor } from '@/lib/agents'
import type { InvestigationResult } from '@/lib/api'

interface ResultsPanelProps {
  data: InvestigationResult
  elapsed: number
}

function Detail({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <details className="group border-t border-line">
      <summary className="flex list-none items-center gap-2 py-4 text-[16px] font-medium [&::-webkit-details-marker]:hidden">
        {title}{count !== undefined && <span className="font-normal text-mute">{count}</span>}
        <ChevronDown size={17} className="ml-auto text-mute transition-transform group-open:rotate-180" />
      </summary>
      <div className="pb-6">{children}</div>
    </details>
  )
}

export default function ResultsPanel({ data, elapsed }: ResultsPanelProps) {
  const [copied, setCopied] = useState(false)
  const { escalation_ticket: ticket, conflicts = [], findings = [], decisions = [], failed_agents: failed = [] } = data
  const reply = data.response ?? ''

  const copy = async () => {
    await navigator.clipboard.writeText(reply)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="step-in flex flex-col gap-5">
      {failed.length > 0 && <FailureNotice agents={failed} causes={data.failure_causes ?? []} />}

      <article className="rounded-[24px] bg-sheet p-6 shadow-[0_0_0_1px_var(--color-line)] sm:p-8">
        <header className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[20px] font-medium tracking-[-.025em]">Reply</h2>
            <p className="text-[14px] text-mute">Ready in {elapsed} seconds</p>
          </div>
          <button type="button" onClick={copy} className="flex h-9 items-center gap-2 rounded-full px-4 text-[14px] font-medium shadow-[inset_0_0_0_1px_var(--color-line)] hover:bg-wash">
            {copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy reply'}
          </button>
        </header>
        <ReplyText text={reply} />
      </article>

      {ticket ? (
        <section aria-label="Ticket" className="rounded-[24px] bg-ink p-6 text-white sm:p-8">
          <h2 className="text-[20px] font-medium tracking-[-.025em]">A person will take this one</h2>
          <p className="mt-2 max-w-[62ch] text-[15px] leading-relaxed text-white/75">{ticket.reason}</p>
          <dl className="mt-5 flex flex-wrap gap-x-10 gap-y-3">
            {[['Team', ticket.team], ['Priority', ticket.priority], ['Ticket', ticket.ticket_id]].map(([label, value]) => value && (
              <div key={label}><dt className="text-[13.5px] text-white/65">{label}</dt><dd className="text-[17px] font-medium">{value}</dd></div>
            ))}
          </dl>
        </section>
      ) : !data.escalated && failed.length === 0 && <p className="px-1 text-[15px] text-mute">No ticket was needed.</p>}

      {conflicts.length > 0 && (
        <section aria-label="Conflicts" className="rounded-[24px] bg-[#fdf0dc] p-6 sm:p-8">
          <h2 className="text-[20px] font-medium tracking-[-.025em]">Two sources disagreed</h2>
          {conflicts.map((c, i) => (
            <div key={i} className="mt-3 max-w-[66ch] text-[15.5px] leading-relaxed">
              <p>{c.description}</p>
              <p className="mt-1.5"><strong className="font-medium">What it used:</strong> {c.resolution}</p>
            </div>
          ))}
        </section>
      )}

      <div className="border-b border-line">
        <Detail title="Findings" count={findings.length}>
          <ul className="flex flex-col gap-5">
            {findings.map((f, i) => (
              <li key={i} className="flex gap-3.5">
                <AgentChip agent={f.agent} className="size-8" />
                <div className="min-w-0 text-[15px] leading-relaxed [overflow-wrap:anywhere]">
                  <p>{f.finding}</p><p className="text-mute">{agentFor(f.agent).name}, {f.confidence} confidence</p>
                </div>
              </li>
            ))}
          </ul>
        </Detail>
        <Detail title="Decisions" count={decisions.length}>
          <ul className="flex flex-col gap-5">
            {decisions.map((d, i) => (
              <li key={i} className="flex gap-3.5">
                <AgentChip agent={d.made_by} className="size-8" />
                <div className="min-w-0 text-[15px] leading-relaxed [overflow-wrap:anywhere]">
                  <p className="font-medium">{d.choice}</p><p className="text-mute">{d.reasoning}</p>
                </div>
              </li>
            ))}
          </ul>
        </Detail>
        <Detail title="Raw data">
          <pre tabIndex={0} className="max-h-[420px] overflow-auto rounded-2xl bg-wash p-5 text-[13px] leading-relaxed">{JSON.stringify(data, null, 2)}</pre>
        </Detail>
      </div>
    </div>
  )
}
