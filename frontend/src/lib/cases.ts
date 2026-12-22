import type { AgentKey } from './agents'

/**
 * Runs recorded from the live system with sample customers (results/eval_report.json, scenarios 2, 3
 * and 5). The agents ran in this order. Questions are exact. Replies are exact excerpts, without the bold marks.
 */
export interface RecordedCase {
  title: string
  customer: string
  question: string
  steps: { agent: AgentKey; found: string }[]
  reply: string[]
  ticket?: { priority: string; team: string }
}

export const CASES: RecordedCase[] = [
  {
    title: 'The docs are wrong',
    customer: 'Bob, Pro plan',
    question: "Your docs say unlimited API calls on Pro but I'm rate-limited after 1000/month.",
    steps: [
      { agent: 'FeatureAgent', found: 'The docs say unlimited. The plan itself allows 1,000 calls a month.' },
      { agent: 'AccountAgent', found: 'Bob is on Pro, and the account is active.' },
      { agent: 'EscalationAgent', found: 'The docs need fixing, so Product gets a ticket.' },
    ],
    reply: [
      'The Pro plan actually allows 1,000 API calls per month … your account is being rate-limited after the 1,000-call threshold, which is the expected behavior for Pro users.',
      'We’ve already opened an internal ticket (ESC-D583B7, Priority P3) to update the documentation and prevent future misunderstandings.',
    ],
    ticket: { priority: 'P3', team: 'Product' },
  },
  {
    title: 'Too many users',
    customer: 'David, Starter plan',
    question: "We have 15 users but plan shows only 10 seats. Help with licensing.",
    steps: [
      { agent: 'AccountAgent', found: '15 users are active on a plan with 10 seats.' },
      { agent: 'ContractAgent', found: 'The contract allows 10 seats.' },
      { agent: 'FeatureAgent', found: 'Pro allows 50 seats. Enterprise has no seat limit.' },
      { agent: 'EscalationAgent', found: 'More users than seats, so Onboarding gets a ticket.' },
    ],
    reply: [
      'Your Starter plan is limited to 10 seats, and you currently have 15 active users, which is over the allowance. … you’ll need to upgrade to either the Pro or Enterprise plan, both of which support 15 or more seats.',
      'I’ve opened an escalation ticket (ESC-689D33, Priority P2) to keep track of your request.',
    ],
    ticket: { priority: 'P2', team: 'Onboarding' },
  },
  {
    title: 'Not in this plan',
    customer: 'Alice, Starter plan',
    question: "I'm on the Starter plan but I need API access for my automation workflow.",
    steps: [
      { agent: 'FeatureAgent', found: 'Starter has no API access. Pro and Enterprise do.' },
      { agent: 'AccountAgent', found: 'Alice is on Starter, and the account is active.' },
      { agent: 'EscalationAgent', found: 'Nothing here needs a person. No ticket.' },
    ],
    reply: [
      'API access is not included in the Starter plan. To use the API for your automation workflow, you would need to upgrade to either the Pro or Enterprise plan.',
      'The Pro plan gives you 1,000 API calls per month, while Enterprise offers unlimited calls.',
    ],
  },
]
