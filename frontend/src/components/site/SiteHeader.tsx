import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Menu, X } from 'lucide-react'
import Logo from './Logo'

const LINKS = [
  { label: 'Real cases', href: '#cases' },
  { label: 'The agents', href: '#agents' },
  { label: 'Hand-off', href: '#handoff' },
  { label: 'Run it', href: '#run' },
  { label: 'Docs', href: '/app/docs' },
]

export default function SiteHeader() {
  const [open, setOpen] = useState(false)
  return (
    <header className="fixed inset-x-0 top-0 z-20 bg-paper/90 backdrop-blur-md">
      <div className="mx-auto grid h-[76px] max-w-[1360px] grid-cols-[1fr_auto] items-center px-5 lg:grid-cols-[1fr_auto_1fr] lg:px-10">
        <Logo />
        <nav aria-label="Main" className="hidden rounded-full p-1 shadow-[inset_0_0_0_1px_var(--color-line)] lg:flex">
          {LINKS.map(l => (
            <a key={l.href} href={l.href} className="rounded-full px-4 py-1.5 text-[14px] font-medium transition-colors hover:bg-wash">{l.label}</a>
          ))}
        </nav>
        <div className="flex items-center gap-2 justify-self-end">
          <Link to="/app" className="flex h-[38px] items-center gap-1.5 rounded-full bg-ink px-4 text-[14px] font-medium text-white hover:bg-black">
            Open console<ArrowUpRight size={14} />
          </Link>
          <button type="button" aria-expanded={open} aria-controls="site-menu" aria-label={open ? 'Close menu' : 'Open menu'}
            onClick={() => setOpen(o => !o)} className="grid size-[38px] place-items-center rounded-full bg-wash lg:hidden">
            {open ? <X size={17} /> : <Menu size={17} />}
          </button>
        </div>
      </div>
      {open && (
        <nav id="site-menu" aria-label="Main" className="border-y border-line bg-paper px-5 pb-5 pt-2 lg:hidden">
          {LINKS.map(l => (
            <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="block py-3 text-[18px] font-medium">{l.label}</a>
          ))}
        </nav>
      )}
    </header>
  )
}
