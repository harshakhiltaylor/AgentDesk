import { useState } from 'react'
import AgentChip from '@/components/AgentChip'
import { agentFor } from '@/lib/agents'
import { CASES } from '@/lib/cases'
import { cn } from '@/lib/utils'

export default function CaseReplay() {
  const [index, setIndex] = useState(0)
  const current = CASES[index]

  return (
    <section id="cases" className="mx-auto max-w-[1360px] px-5 py-24 lg:px-10 lg:py-32">
      <div className="grid gap-x-16 gap-y-10 lg:grid-cols-[380px_1fr]">
        <div>
          <h2 className="display text-[clamp(44px,5vw,68px)]">Watch it check.</h2>
          <p className="mt-5 max-w-[34ch] text-[17px] leading-relaxed text-mute">
            Three real runs with sample customers. Pick a question to see who looked at what.
          </p>
          <div className="mt-9 flex flex-col gap-1.5">
            {CASES.map((c, i) => (
              <button key={c.title} type="button" aria-pressed={i === index} onClick={() => setIndex(i)}
                className={cn('rounded-2xl px-5 py-4 text-left transition-colors',
                  i === index ? 'bg-ink text-white' : 'hover:bg-wash')}>
                <span className="block text-[17px] font-medium tracking-[-.02em]">{c.title}</span>
                <span className={cn('text-[14px]', i === index ? 'text-white/70' : 'text-mute')}>{c.customer}</span>
              </button>
            ))}
          </div>
        </div>

        <div key={index} className="overflow-hidden rounded-[28px] bg-sheet shadow-[0_0_0_1px_var(--color-line),0_40px_70px_-50px_rgb(40_35_25/.4)]">
          <blockquote className="border-b border-line p-7 sm:p-10">
            <p className="max-w-[46ch] text-[clamp(19px,1.9vw,24px)] leading-snug tracking-[-.02em]">{current.question}</p>
          </blockquote>
          <div className="grid xl:grid-cols-2">
            <ol className="p-7 sm:p-10 xl:border-r xl:border-line">
              {current.steps.map((step, i) => (
                <li key={step.agent} className="step-in relative flex gap-4 pb-7 last:pb-0" style={{ animationDelay: `${i * 320}ms` }}>
                  {i < current.steps.length - 1 && <span aria-hidden className="absolute bottom-0 left-[17.5px] top-9 w-px bg-line" />}
                  <AgentChip agent={step.agent} />
                  <div className="pt-0.5">
                    <p className="font-medium tracking-[-.015em]">{agentFor(step.agent).name}</p>
                    <p className="mt-0.5 text-[15px] leading-normal text-mute">{step.found}</p>
                  </div>
                </li>
              ))}
            </ol>
            <div className="step-in flex flex-col bg-paper p-7 sm:p-10" style={{ animationDelay: `${current.steps.length * 320}ms` }}>
              <p className="font-medium tracking-[-.015em]">The reply</p>
              {current.reply.map(p => <p key={p} className="mt-3 text-[15.5px] leading-relaxed">{p}</p>)}
              <p className="mt-auto pt-7 text-[14px] text-mute">
                {current.ticket
                  ? <><strong className="font-medium text-ink">{current.ticket.priority} ticket</strong> sent to {current.ticket.team}</>
                  : 'Answered without a ticket'}
              </p>
            </div>
          </div>
        </div>
      </div>
      <p className="mt-6 text-[14px] text-mute lg:text-right">Replies are excerpts. Steps are summarised.</p>
    </section>
  )
}
