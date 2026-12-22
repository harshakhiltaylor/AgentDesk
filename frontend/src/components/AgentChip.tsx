import { agentFor } from '@/lib/agents'
import { cn } from '@/lib/utils'

export default function AgentChip({ agent, className }: { agent: string; className?: string }) {
  return <img src={agentFor(agent).icon} alt="" className={cn('agent-icon size-9 shrink-0', className)} />
}
