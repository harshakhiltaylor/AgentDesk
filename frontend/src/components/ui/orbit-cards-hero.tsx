import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowRight, Pause, Play } from 'lucide-react'
import { AGENTS, type AgentKey } from '@/lib/agents'
import AgentChip from '@/components/AgentChip'
import portrait from '@/assets/hero/portrait.webp'
import './orbit-cards-hero.css'

/*
 * The art is drawn on a fixed 1440x981 stage and scaled to fit. On narrow screens the text leaves
 * the stage and becomes normal page text, and only the head and its ring are scaled.
 */
const STAGE = 1440
const STACKED = 1100   // keep in step with the media query in the CSS file

const RADIUS = 339     // of the cylinder the panels sit on
const MAX_STEP = 3.4   // degrees covered by one flat slice
const RAD = Math.PI / 180

interface Panel {
  agent: AgentKey
  note: string
  angle: number
  arc: number
  y: number
  h: number
}

/** One card per agent, spread evenly and alternating between a high and a low row. */
const PANELS: Panel[] = [
  { agent: 'OrchestratorAgent', note: 'Decides who looks next.', angle: -18, arc: 33.5, y: -34, h: 84 },
  { agent: 'AccountAgent', note: 'Plan, billing, seats.', angle: 33, arc: 30, y: 98, h: 76 },
  { agent: 'FeatureAgent', note: 'What each plan includes.', angle: 85, arc: 34, y: -12, h: 80 },
  { agent: 'EscalationAgent', note: 'Calls in a person.', angle: 136, arc: 30, y: 108, h: 76 },
  { agent: 'ContractAgent', note: 'Terms and SLA.', angle: -172, arc: 30, y: -30, h: 84 },
  { agent: 'GuardrailsAgent', note: 'Checks the request.', angle: -121, arc: 31, y: 100, h: 76 },
  { agent: 'SynthesisAgent', note: 'Writes the answer.', angle: -69, arc: 30, y: 44, h: 78 },
]

function PanelFace({ panel, width }: { panel: Panel; width: number }) {
  const { agent, note, h } = panel
  const { name, icon } = AGENTS[agent]
  return (
    <div className="pn" style={{ width, height: h }}>
      <div className="ct">
        <img src={icon} alt="" />
        <b style={{ top: h / 2 - 21 }}>{name}</b>
        <small style={{ top: h / 2 + 4 }}>{note}</small>
      </div>
    </div>
  )
}

/** A panel cut into flat vertical slices around the cylinder, so that it looks curved. */
function CurvedPanel({ panel }: { panel: Panel }) {
  const count = Math.ceil(panel.arc / MAX_STEP)
  const step = panel.arc / count
  const width = RADIUS * panel.arc * RAD
  const slice = width / count
  const chord = 2 * RADIUS * Math.sin(step * RAD / 2) + 1.2
  const depth = RADIUS * Math.cos(step * RAD / 2)
  return Array.from({ length: count }, (_, i) => (
    <div key={i} className="st" style={{
      width: chord, height: panel.h, left: -chord / 2, top: panel.y - panel.h / 2,
      transform: `rotateY(${panel.angle - panel.arc / 2 + step * (i + .5)}deg) translateZ(${depth}px)`,
    }}>
      <div style={{ position: 'absolute', top: 0, left: -(i * slice) - (chord - slice) / 2 }}>
        <PanelFace panel={panel} width={width} />
      </div>
    </div>
  ))
}

export interface OrbitHeroProps {
  titleLine1: string
  titleLine2: string
  subtitle: string
  primary: { label: string; to: string }
  secondary: { label: string; href: string }
  /** Seconds for one full turn of the ring */
  ringSeconds?: number
}

export function OrbitHero({ titleLine1, titleLine2, subtitle, primary, secondary, ringSeconds = 46 }: OrbitHeroProps) {
  const root = useRef<HTMLElement>(null)
  const spin = useRef<HTMLDivElement>(null)
  const angle = useRef(0)
  const [paused, setPaused] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)

  useLayoutEffect(() => {
    const el = root.current!
    const fit = () => {
      const w = el.clientWidth
      const scale = innerWidth <= STACKED ? Math.min(w / 640, 1.15) : Math.min(w / STAGE, 1.2)
      el.style.setProperty('--oh-s', String(scale))
    }
    fit()
    const observer = new ResizeObserver(fit)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Turn the ring. Runs only while it is on screen.
  useEffect(() => {
    const ring = spin.current!
    const place = () => {
      ring.style.transform = `rotateY(${angle.current}deg)`
      PANELS.forEach((p, i) =>
        ring.children[i].classList.toggle('bk', Math.cos((p.angle + angle.current) * RAD) < .02))
    }
    place()
    if (paused) return

    let frame = 0
    let last = 0
    const turn = (now: number) => {
      if (last) angle.current = (angle.current + (now - last) / 1000 * 360 / ringSeconds) % 360
      last = now
      place()
      frame = requestAnimationFrame(turn)
    }
    const visible = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame)
      last = 0
      if (entry.isIntersecting) frame = requestAnimationFrame(turn)
    })
    visible.observe(root.current!)
    return () => { visible.disconnect(); cancelAnimationFrame(frame) }
  }, [paused, ringSeconds])

  return (
    <section ref={root} className={`oh${paused ? ' paused' : ''}`}>
      <div className="oh-copy">
        <h1 className="h1"><span className="l1">{titleLine1}</span> <span className="l2">{titleLine2}</span></h1>
        <p className="sub">{subtitle}</p>
        <div className="btns">
          <Link className="btn go" to={primary.to}>{primary.label}<ArrowRight size={15} /></Link>
          <a className="btn watch" href={secondary.href}><i><ArrowDown size={12} strokeWidth={2.5} /></i>{secondary.label}</a>
        </div>
      </div>

      <div className="oh-art" aria-hidden>
        <div className="oh-stage">
          <svg className="lines" viewBox="0 0 1440 981">
            <path className="base" style={{ '--len': 240 } as CSSProperties} d="M219 446C219 520 262 598 420 612" />
            <path className="base" style={{ '--len': 230 } as CSSProperties} d="M1216 548C1214 604 1176 646 1016 662" />
            <path className="pulse" d="M219 446C219 520 262 598 420 612" />
            <path className="pulse r" d="M1216 548C1214 604 1176 646 1016 662" />
          </svg>

          <div className="scene"><div className="world">
            <img className="man" src={portrait} alt="" />
            <div className="ringwrap"><div className="orb">
              <div className="path" />
              <div className="spin" ref={spin}>
                {PANELS.map((panel, i) => <div key={i} className="pnl"><CurvedPanel panel={panel} /></div>)}
              </div>
            </div></div>
          </div></div>

          <div className="card cardL"><div className="float">
            <span className="wave"><b /><b /><b /><b /><b /></span>
            <h4>Every answer,<br />checked first.</h4>
            <p>Plan, billing, contract<br />and docs.</p>
          </div></div>
          <div className="card cardR"><div className="float">
            <span className="stack">
              <AgentChip agent="ContractAgent" /><AgentChip agent="AccountAgent" /><AgentChip agent="EscalationAgent" />
            </span>
            <h4>Needs a person?<br />It says so.</h4>
            <p>And opens a ticket<br />for the right team.</p>
          </div></div>

          <div className="badge">
            <svg className="round" viewBox="0 0 90 90">
              <defs><path id="oh-circ" d="M45 45m-36 0a36 36 0 1 1 72 0a36 36 0 1 1 -72 0" /></defs>
              <text><textPath href="#oh-circ" textLength="222">CHECKED BEFORE YOU SEND IT •</textPath></text>
            </svg>
            <svg className="star" viewBox="-15 -15 30 30"><path d="M0-15C1-4 3-1.6 13 0C3 1.6 1 4 0 15C-1 4-3 1.6-13 0C-3-1.6-1-4 0-15Z" fill="#141414" /></svg>
          </div>

          <p className="corner bl">Seven agents.<br />One clear reply.</p>
          <p className="corner br">Less guessing.<br />More answers.</p>
        </div>
      </div>

      <button type="button" className="oh-pause" onClick={() => setPaused(p => !p)}>
        {paused ? <Play size={13} /> : <Pause size={13} />}{paused ? 'Play motion' : 'Pause motion'}
      </button>
    </section>
  )
}
