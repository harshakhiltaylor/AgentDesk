import guardrails from '@/assets/agents/guardrails.svg'
import orchestrator from '@/assets/agents/orchestrator.svg'
import account from '@/assets/agents/account.svg'
import features from '@/assets/agents/features.svg'
import contract from '@/assets/agents/contract.svg'
import escalation from '@/assets/agents/escalation.svg'
import reply from '@/assets/agents/reply.svg'

export interface Agent {
  name: string
  /** Address of the icon, tile included */
  icon: string
  /** Shown while the agent is working */
  working: string
  /** Shown on the site */
  job: string
}

/** Keys are the agent names the API sends. */
export const AGENTS = {
  GuardrailsAgent: {
    name: 'Guardrails', icon: guardrails,
    working: 'Checking the request for security problems',
    job: 'Stops prompt injection and unsafe requests before anything else runs.',
  },
  OrchestratorAgent: {
    name: 'Orchestrator', icon: orchestrator,
    working: 'Deciding what to look at next',
    job: 'Reads the question, picks the next agent, and decides when there is enough to answer.',
  },
  AccountAgent: {
    name: 'Account', icon: account,
    working: 'Looking up plan, billing and account status',
    job: 'Looks up the plan, billing status, and how many seats are in use.',
  },
  FeatureAgent: {
    name: 'Features', icon: features,
    working: 'Checking feature availability and limits',
    job: 'Knows what each plan includes, and compares the docs with the real limits.',
  },
  ContractAgent: {
    name: 'Contract', icon: contract,
    working: 'Checking contract terms and SLA',
    job: 'Reads the contract terms and works out whether a response time was missed.',
  },
  EscalationAgent: {
    name: 'Escalation', icon: escalation,
    working: 'Deciding whether a person needs to step in',
    job: 'Decides if a person is needed, then sets the priority and the team.',
  },
  SynthesisAgent: {
    name: 'Reply', icon: reply,
    working: 'Writing the reply',
    job: 'Turns the findings into one clear reply, with the ticket number if there is one.',
  },
} satisfies Record<string, Agent>

export type AgentKey = keyof typeof AGENTS

export function agentFor(key: string): Agent {
  return AGENTS[key as AgentKey] ?? {
    name: key.replace(/Agent$/, ''), icon: reply, working: 'Working', job: '',
  }
}
