// Accepts "https://host", a bare "host", or "/" for the same address as this page
const rawUrl = (import.meta.env.VITE_API_URL || 'http://localhost:5001').replace(/\/+$/, '')
export const API_BASE = (!rawUrl || /^https?:\/\//.test(rawUrl) ? rawUrl : `https://${rawUrl}`) + '/api'

// ─── Types ──────────────────────────────────────────────────────────────────

export interface Customer {
  id: string
  name: string
  company: string
  plan: string
  status: string
}

export interface Finding {
  agent: string
  finding: string
  confidence: 'high' | 'medium' | 'low'
  data?: Record<string, unknown>
}

export interface Decision {
  decision_point: string
  made_by: string
  choice: string
  reasoning: string
}

export interface Conflict {
  source_a: string
  source_b: string
  description: string
  resolution: string
}

export interface EscalationTicket {
  ticket_id: string
  priority: string
  team?: string
  created_at: string
  reason: string
}

export interface InvestigationResult {
  success: boolean
  session_id?: string
  conversation_id?: string
  response?: string
  plan?: string[]
  plan_reasoning?: string
  complexity?: 'low' | 'medium' | 'high'
  escalated?: boolean
  escalation_ticket?: EscalationTicket | null
  conflicts?: Conflict[]
  findings?: Finding[]
  decisions?: Decision[]
  failed_agents?: string[]
  failure_causes?: string[]
  error?: string
}

// ─── API calls ──────────────────────────────────────────────────────────────

export async function getHealth(): Promise<{ status: string; stack: string }> {
  const res = await fetch(`${API_BASE}/health`, { signal: AbortSignal.timeout(4000) })
  if (!res.ok) throw new Error(`Health check failed: ${res.status}`)
  return res.json()
}

export async function getCustomers(): Promise<Customer[]> {
  const res = await fetch(`${API_BASE}/customers`, { signal: AbortSignal.timeout(6000) })
  if (!res.ok) throw new Error(`Failed to fetch customers: ${res.status}`)
  return res.json()
}

export interface PlanRules {
  api_rate_limit: number | null
  seats_limit: number | null
  [feature: string]: boolean | number | null
}

export interface FeatureDoc {
  feature: string
  name: string
  description: string
  setup: string
  plans: string[]
  note: string | null
}

export interface Knowledge {
  plans: Record<string, PlanRules>
  features: FeatureDoc[]
}

export async function getKnowledge(): Promise<Knowledge> {
  const res = await fetch(`${API_BASE}/knowledge`, { signal: AbortSignal.timeout(6000) })
  if (!res.ok) throw new Error(`Failed to fetch docs: ${res.status}`)
  return res.json()
}

type StreamMessage =
  | { type: 'step'; agent: string }
  | { type: 'result'; data: InvestigationResult }
  | { type: 'error'; error: string }

/** Runs a query and calls onStep each time an agent starts. */
export async function streamQuery(
  query: string,
  customerId: string | null,
  conversationId: string | null,
  onStep: (agent: string) => void,
): Promise<InvestigationResult> {
  const res = await fetch(`${API_BASE}/query/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, customer_id: customerId, conversation_id: conversationId }),
    signal: AbortSignal.timeout(180000),
  })
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.error ?? `Request failed: ${res.status}`)
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += value
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    for (const line of lines.filter(Boolean)) {
      const message = JSON.parse(line) as StreamMessage
      if (message.type === 'step') onStep(message.agent)
      else if (message.type === 'result') return message.data
      else throw new Error(message.error)
    }
  }
  throw new Error('The connection closed before the answer arrived. Please try again.')
}
