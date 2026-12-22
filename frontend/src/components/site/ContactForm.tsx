import { useState, type FormEvent } from 'react'

const EMAIL = 'harshtailor433@gmail.com'
const field = 'mt-2 w-full rounded-xl bg-sheet px-4 py-3 text-[16px] shadow-[inset_0_0_0_1px_var(--color-line)] placeholder:text-mute/70'

/** There is no mail server, so this opens the visitor's own mail app with the message filled in. */
export default function ContactForm() {
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')

  const send = (e: FormEvent) => {
    e.preventDefault()
    const subject = encodeURIComponent(`AgentDesk: message from ${name}`)
    location.href = `mailto:${EMAIL}?subject=${subject}&body=${encodeURIComponent(message)}`
  }

  return (
    <form onSubmit={send} className="flex flex-col gap-5">
      <label className="text-[15px] font-medium">Your name
        <input required autoComplete="name" value={name} onChange={e => setName(e.target.value)} className={field} />
      </label>
      <label className="text-[15px] font-medium">Message
        <textarea required rows={5} value={message} onChange={e => setMessage(e.target.value)} className={field}
          placeholder="What does your support team answer most often?" />
      </label>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <button className="h-12 rounded-full bg-ink px-6 text-[15.5px] font-medium text-white hover:bg-black">Write the email</button>
        <p className="text-[14px] text-mute">Opens your mail app. Or write to <a className="text-ink underline underline-offset-4" href={`mailto:${EMAIL}`}>{EMAIL}</a>.</p>
      </div>
    </form>
  )
}
