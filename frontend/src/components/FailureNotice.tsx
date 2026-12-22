import { agentFor } from '@/lib/agents'

/** Keys are the codes from failure_cause() in agents/llm_client.py. */
const CAUSES: Record<string, { title: string; fix: string }> = {
  daily_limit: {
    title: 'The daily Groq limit is used up',
    fix: 'Try again in a few hours, or move to a Groq plan with a higher limit.',
  },
  rate_limit: { title: 'Groq is getting too many requests right now', fix: 'Wait a minute, then send the question again.' },
  bad_key: { title: 'Groq did not accept the API key', fix: 'Check GROQ_API_KEY in the .env file, then restart the backend.' },
  unreachable: { title: 'Groq could not be reached', fix: 'Check the internet connection of the backend, then send the question again.' },
  provider_down: { title: 'Groq is having problems', fix: 'Wait a few minutes, then send the question again.' },
  bad_reply: { title: 'The AI model sent a reply that could not be used', fix: 'Send the question again.' },
  other: { title: 'The AI model call failed', fix: 'The backend log has the details.' },
}

export default function FailureNotice({ agents, causes }: { agents: string[]; causes: string[] }) {
  const reasons = (causes.length ? causes : ['other']).map(c => CAUSES[c] ?? CAUSES.other)
  const names = agents.map(a => agentFor(a).name).join(', ')
  const noAnswer = agents.some(a => a === 'SynthesisAgent' || a === 'GuardrailsAgent')

  return (
    <section role="alert" className="rounded-[24px] bg-[#fdf0dc] p-6 text-[15.5px] leading-relaxed sm:px-8">
      {reasons.map(r => (
        <div key={r.title} className="mb-3">
          <h2 className="text-[18px] font-medium tracking-[-.02em]">{r.title}</h2>
          <p>{r.fix}</p>
        </div>
      ))}
      <p className="text-warn">
        {noAnswer ? 'The text below is a standard message, not an AI answer.' : 'Check the reply before you use it.'} Could not finish: {names}.
      </p>
    </section>
  )
}
