export interface Scenario {
  title: string
  query: string
  customerId: string
}

export const SCENARIOS: Scenario[] = [
  {
    title: 'Turn on dark mode',
    query: 'How do I enable dark mode in my account?',
    customerId: 'CUST-001',
  },
  {
    title: 'API access on Starter',
    query: "I'm on the Starter plan but I need API access for my automation workflow. What are my options?",
    customerId: 'CUST-001',
  },
  {
    title: 'Docs promise unlimited calls',
    query:
      'Your documentation says the Pro plan includes unlimited API calls, but I\'m getting rate limit errors after 1000 calls/month. My account shows Pro. Is this a bug or am I misunderstanding something?',
    customerId: 'CUST-002',
  },
  {
    title: 'Ten days without a response',
    query:
      'I have been waiting 10 days for a response on a critical production issue. My company has a contract with a 24-hour SLA guarantee. This is costing us $500 per day in lost revenue. Please verify the SLA was violated and escalate immediately.',
    customerId: 'CUST-003',
  },
  {
    title: '15 users on 10 seats',
    query:
      'Our company just migrated from a competitor platform. We have 15 users but the plan shows only 10 seats. Can you help me understand the licensing model and set up all our users?',
    customerId: 'CUST-004',
  },
]
