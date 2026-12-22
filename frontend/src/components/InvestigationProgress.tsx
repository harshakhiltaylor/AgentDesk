import { ShieldCheck, Brain, User, Puzzle, FileText, AlertOctagon, PenLine } from 'lucide-react'

interface InvestigationProgressProps {
  isLoading: boolean
  /** Agents started so far, in order. The last one is running now. */
  steps: string[]
}

const AGENTS: Record<string, { icon: typeof Brain; label: string }> = {
  GuardrailsAgent:   { icon: ShieldCheck,  label: 'Checking the request for security problems…' },
  OrchestratorAgent: { icon: Brain,        label: 'Orchestrator deciding what to look at next…' },
  AccountAgent:      { icon: User,         label: 'Looking up plan, billing and account status…' },
  FeatureAgent:      { icon: Puzzle,       label: 'Checking feature availability and limits…' },
  ContractAgent:     { icon: FileText,     label: 'Checking contract terms and SLA…' },
  EscalationAgent:   { icon: AlertOctagon, label: 'Deciding whether a person needs to step in…' },
  SynthesisAgent:    { icon: PenLine,      label: 'Writing the reply…' },
}

export default function InvestigationProgress({ isLoading, steps }: InvestigationProgressProps) {
  if (!isLoading) return null

  const current  = AGENTS[steps[steps.length - 1]] ?? { icon: Brain, label: 'Sending the request…' }
  const StepIcon = current.icon

  return (
    <div style={{
      borderRadius: 16,
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-subtle)',
      padding: '20px 24px',
      marginBottom: 20,
    }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{
            width: 8, height: 8, borderRadius: '50%',
            background: 'var(--accent)',
            animation: 'pulse-dot 1.2s infinite',
          }} />
          <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>
            Investigation Running
          </span>
        </div>
        <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'monospace' }}>
          Step {Math.max(steps.length, 1)}
        </span>
      </div>

      {/* Current step */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <div style={{
          width: 32, height: 32, borderRadius: 8, flexShrink: 0,
          background: 'var(--accent-soft)',
          border: '1px solid rgba(59,130,246,0.18)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <StepIcon size={15} color="var(--accent)" strokeWidth={2} />
        </div>
        <span style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.45 }}>
          {current.label}
        </span>
      </div>

      {/* Agents that have run */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 16 }}>
        {steps.map((agent, i) => (
          <span key={i} className="agent-badge" style={{ opacity: i === steps.length - 1 ? 1 : 0.55 }}>
            {agent}
          </span>
        ))}
      </div>
    </div>
  )
}
