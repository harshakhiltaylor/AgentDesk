import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, Copy, Plus } from 'lucide-react'
import AgentChip from '@/components/AgentChip'
import CaseReplay from '@/components/site/CaseReplay'
import ContactForm from '@/components/site/ContactForm'
import Logo from '@/components/site/Logo'
import SiteHeader from '@/components/site/SiteHeader'
import { OrbitHero } from '@/components/ui/orbit-cards-hero'
import { AGENTS } from '@/lib/agents'
import moon from '@/assets/hero/moon.webp'
import sky from '@/assets/hero/sky.webp'

const REPO = 'https://github.com/harshakhiltaylor/AgentDesk'
const COMMANDS = `git clone ${REPO}.git
cd AgentDesk
cp .env.example .env     # add your GROQ_API_KEY
docker compose up -d --build`

const ALWAYS_A_PERSON = [
  { when: 'A response time was missed', team: 'Customer Success', priority: 'P1' },
  { when: 'The account is suspended', team: 'Account Management', priority: 'P1' },
  { when: 'The customer ID does not exist', team: 'Support Tier 2', priority: 'P2' },
]

const FACTS = [
  { title: 'Every step is traced', text: 'See each agent, model call and lookup with its time, tokens and errors. Built on OpenTelemetry.' },
  { title: 'Follow-ups make sense', text: 'It remembers the last three turns of a conversation, and never mixes two customers.' },
  { title: 'Failures are not hidden', text: 'If an agent cannot finish, the result says so instead of inventing an answer.' },
  { title: 'It runs on your own database', text: 'Customers, contracts and tickets live in PostgreSQL. The details used for an answer are sent to Groq, which runs the model.' },
]

const QUESTIONS = [
  { q: 'Does it send replies to customers by itself?', a: 'No. It writes the reply and opens the ticket. Sending the reply is up to you.' },
  { q: 'Which AI model does it use?', a: 'GPT-OSS 120B, hosted by Groq. If that model is busy, it switches to GPT-OSS 20B.' },
  { q: 'Can I try it with my own customers?', a: 'The console comes with 25 sample customers. User accounts are not built yet, so please do not load real customer data on a public address.' },
  { q: 'What do I need to run it?', a: 'Docker and a Groq API key. Everything else starts with one command.' },
]

export default function LandingPage() {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(COMMANDS)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <>
      <SiteHeader />
      <main>
        <OrbitHero
          titleLine1="Support answers"
          titleLine2="that check out."
          subtitle="AgentDesk checks the customer's plan, contract and docs, then replies or opens a ticket for the right team."
          primary={{ label: 'Try the console', to: '/app' }}
          secondary={{ label: 'See real cases', href: '#cases' }}
        />

        <CaseReplay />

        <section id="agents" className="border-t border-line">
          <div className="mx-auto grid max-w-[1360px] gap-x-16 gap-y-12 px-5 py-24 lg:grid-cols-[380px_1fr] lg:px-10 lg:py-32">
            <div className="lg:sticky lg:top-32 lg:self-start">
              <h2 className="display text-[clamp(44px,5vw,68px)]">Seven agents. One job each.</h2>
              <p className="mt-5 max-w-[34ch] text-[17px] leading-relaxed text-mute">
                The Orchestrator only calls the ones a question needs. A simple question takes a short path.
              </p>
            </div>
            <ul>
              {Object.entries(AGENTS).map(([key, agent]) => (
                <li key={key} className="grid grid-cols-[auto_1fr] items-center gap-x-5 border-b border-line py-6 first:pt-0 last:border-0 sm:grid-cols-[auto_180px_1fr]">
                  <AgentChip agent={key} className="size-12 rounded-[14px]" />
                  <h3 className="text-[22px] font-medium tracking-[-.03em]">{agent.name}</h3>
                  <p className="col-start-2 mt-1 text-[16px] leading-normal text-mute sm:col-start-3 sm:mt-0">{agent.job}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="handoff" className="px-3 lg:px-5">
          <div className="relative overflow-hidden rounded-[36px] bg-black text-white">
            <img src={moon} alt="" loading="lazy" className="absolute bottom-0 right-0 h-full w-full object-cover object-right-bottom opacity-45 lg:w-[62%] lg:opacity-90" />
            <div className="absolute inset-0 bg-linear-to-r from-black via-black/75 to-transparent" />
            <div className="relative mx-auto max-w-[1320px] px-6 py-20 sm:px-10 lg:py-32">
              <h2 className="display max-w-[11ch] text-[clamp(44px,6vw,84px)]">Some answers need a person.</h2>
              <p className="mt-6 max-w-[44ch] text-[17px] leading-relaxed text-white/75">
                Three cases always go to your team. These are fixed rules in the code, so the model cannot talk its way past them.
              </p>
              <ul className="mt-12 max-w-[600px]">
                {ALWAYS_A_PERSON.map(rule => (
                  <li key={rule.when} className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-1 border-t border-white/20 py-5">
                    <span className="text-[19px] font-medium tracking-[-.02em]">{rule.when}</span>
                    <span className="text-[15px] text-white/75">{rule.priority} to {rule.team}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-[1360px] px-5 py-24 lg:px-10 lg:py-32">
          <h2 className="display max-w-[14ch] text-[clamp(44px,5vw,68px)]">You can always see why.</h2>
          <dl className="mt-14 grid gap-x-16 gap-y-11 sm:grid-cols-2">
            {FACTS.map(f => (
              <div key={f.title}>
                <dt className="text-[22px] font-medium tracking-[-.03em]">{f.title}</dt>
                <dd className="mt-2 max-w-[46ch] text-[16px] leading-relaxed text-mute">{f.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section id="run" className="bg-wash">
          <div className="mx-auto grid max-w-[1360px] items-center gap-x-16 gap-y-10 px-5 py-24 lg:grid-cols-2 lg:px-10">
            <div>
              <h2 className="display text-[clamp(44px,5vw,68px)]">Run it yourself.</h2>
              <p className="mt-5 max-w-[42ch] text-[17px] leading-relaxed text-mute">
                The site, API, database and trace viewer start together in Docker. The code is on GitHub.
              </p>
              <a href={REPO} className="mt-7 inline-flex h-12 items-center rounded-full bg-sheet px-6 text-[15.5px] font-medium shadow-[inset_0_0_0_1px_var(--color-line)] hover:bg-paper">View the code</a>
            </div>
            <div className="relative min-w-0 rounded-[24px] bg-ink text-white">
              <button type="button" onClick={copy} className="absolute right-3 top-3 flex h-9 items-center gap-2 rounded-full bg-[#2b2b2b] px-3.5 text-[13.5px] hover:bg-[#3a3a3a]">
                {copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy'}
              </button>
              <pre tabIndex={0} aria-label="Install commands" className="overflow-x-auto p-7 pt-16 text-[14px] leading-[1.9]"><code>{COMMANDS}</code></pre>
            </div>
          </div>
        </section>

        <section id="questions" className="mx-auto grid max-w-[1360px] gap-x-16 gap-y-20 px-5 py-24 lg:grid-cols-2 lg:px-10 lg:py-32">
          <div>
            <h2 className="display text-[clamp(40px,4vw,56px)]">Good to know</h2>
            <div className="mt-8">
              {QUESTIONS.map(({ q, a }) => (
                <details key={q} className="group border-b border-line">
                  <summary className="flex list-none items-center justify-between gap-6 py-5 text-[18px] font-medium tracking-[-.02em] [&::-webkit-details-marker]:hidden">
                    {q}<Plus size={18} className="shrink-0 transition-transform group-open:rotate-45" />
                  </summary>
                  <p className="max-w-[56ch] pb-6 text-[16px] leading-relaxed text-mute">{a}</p>
                </details>
              ))}
            </div>
          </div>
          <div id="contact" className="scroll-mt-28">
            <h2 className="display text-[clamp(40px,4vw,56px)]">Talk to the maker</h2>
            <p className="mb-8 mt-4 max-w-[46ch] text-[16px] leading-relaxed text-mute">AgentDesk is built by Harsh Tailor.</p>
            <ContactForm />
          </div>
        </section>

        <section className="relative overflow-hidden px-5 py-28 text-center lg:py-40">
          <img src={sky} alt="" loading="lazy" className="absolute inset-0 size-full object-cover opacity-60" />
          <div className="absolute inset-0 bg-linear-to-b from-paper via-transparent to-transparent" />
          <div className="relative">
            <h2 className="display text-[clamp(52px,8vw,118px)]">Ask it a hard one.</h2>
            <Link to="/app" className="mt-10 inline-flex h-[52px] items-center gap-2.5 rounded-full bg-ink px-7 text-[16px] font-medium text-white hover:bg-black">
              Try the console<ArrowRight size={16} />
            </Link>
          </div>
        </section>
      </main>

      <footer className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-x-10 gap-y-4 px-5 py-10 text-[14.5px] text-mute lg:px-10">
        <Logo />
        <nav aria-label="Footer" className="flex flex-wrap gap-x-7 gap-y-2">
          <Link to="/app" className="hover:text-ink">Console</Link>
          <Link to="/app/docs" className="hover:text-ink">Docs</Link>
          <a href={REPO} className="hover:text-ink">GitHub</a>
          <a href="#questions" className="hover:text-ink">Questions</a>
          <a href="#contact" className="hover:text-ink">Contact</a>
        </nav>
      </footer>
    </>
  )
}
