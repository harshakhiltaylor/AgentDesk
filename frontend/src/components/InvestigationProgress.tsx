import AgentChip from './AgentChip'
import { agentFor } from '@/lib/agents'

interface InvestigationProgressProps {
  isLoading: boolean
  /** Agents started so far, in order. While loading, the last one is running now. */
  steps: string[]
}

export default function InvestigationProgress({ isLoading, steps }: InvestigationProgressProps) {
  return (
    <section aria-label="Agent steps" aria-live="polite">
      <h2 className="text-[17px] font-medium tracking-[-.02em]">{isLoading ? 'Working on it' : 'How it got there'}</h2>
      {steps.length === 0 && <p className="mt-3 text-[15px] text-mute">Sending the question</p>}
      <ol className="mt-5">
        {steps.map((step, i) => {
          const running = isLoading && i === steps.length - 1
          const { name, working } = agentFor(step)
          return (
            <li key={i} className="step-in relative flex gap-3.5 pb-5 last:pb-0">
              {i < steps.length - 1 && <span aria-hidden className="absolute bottom-0 left-[15.5px] top-8 w-px bg-line" />}
              <AgentChip agent={step} className={`size-8 ${running ? 'working' : ''}`} />
              <div className="min-w-0">
                <p className="text-[15px] font-medium leading-tight">{name}</p>
                <p className="mt-0.5 text-[13.5px] leading-snug text-mute">{working}</p>
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
