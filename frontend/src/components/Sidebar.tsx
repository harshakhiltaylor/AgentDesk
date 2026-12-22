import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import { getCustomers, type Customer } from '@/lib/api'
import { SCENARIOS, type Scenario } from '@/lib/scenarios'
import { cn } from '@/lib/utils'

interface SidebarProps {
  customer: Customer | null
  onSelectCustomer: (customer: Customer | null) => void
  query: string
  onSelectScenario: (scenario: Scenario, customer: Customer | null) => void
  disabled: boolean
}

export default function Sidebar({ customer, onSelectCustomer, query, onSelectScenario, disabled }: SidebarProps) {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [failed, setFailed] = useState(false)

  useEffect(() => { getCustomers().then(setCustomers).catch(() => setFailed(true)) }, [])

  const find = (id: string) => customers.find(c => c.id === id) ?? null

  return (
    <aside className="flex flex-col gap-9">
      <div>
        <label htmlFor="customer" className="text-[15px] font-medium">Who is asking?</label>
        <div className="relative mt-2.5">
        <select id="customer" disabled={disabled} value={customer?.id ?? ''} onChange={e => onSelectCustomer(find(e.target.value))}
          className="h-12 w-full appearance-none truncate rounded-xl bg-sheet pl-3.5 pr-10 text-[15.5px] shadow-[inset_0_0_0_1px_var(--color-line)] disabled:opacity-60">
          <option value="">No customer selected</option>
          {customers.map(c => <option key={c.id} value={c.id}>{c.name}, {c.company}</option>)}
        </select>
        <ChevronDown aria-hidden size={17} className="pointer-events-none absolute right-3.5 top-[15.5px] text-mute" />
        </div>
        {failed && <p role="alert" className="mt-2 text-[14px] text-bad">Customers could not be loaded. Check that the backend is running, then reload the page.</p>}
        {customer && (
          <p className="mt-3 text-[14.5px] text-mute">
            <span className="capitalize">{customer.plan}</span> plan,{' '}
            <span className={customer.status === 'active' ? 'text-ok' : 'font-medium text-bad'}>{customer.status}</span>
          </p>
        )}
      </div>

      <div>
        <h2 className="text-[15px] font-medium">Try an example</h2>
        <ul className="mt-2.5 flex flex-col gap-1">
          {SCENARIOS.map(s => (
            <li key={s.title}>
              <button type="button" disabled={disabled} aria-pressed={query === s.query} onClick={() => onSelectScenario(s, find(s.customerId))}
                className={cn('w-full rounded-xl px-3.5 py-2.5 text-left text-[15px] transition-colors disabled:opacity-60',
                  query === s.query ? 'bg-ink text-white' : 'hover:bg-wash')}>{s.title}</button>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-[14.5px] leading-relaxed text-mute">
          Not sure what to ask? <Link to="/app/docs" className="text-ink underline underline-offset-4">Read the docs</Link>
        </p>
      </div>
    </aside>
  )
}
