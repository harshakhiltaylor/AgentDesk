import type { ReactNode } from 'react'

/** **bold** and *italic* only. Everything else stays text, so a reply can never inject HTML. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g).map((part, i) => {
    if (/^\*\*.+\*\*$/.test(part)) return <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>
    if (/^\*.+\*$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>
    return part
  })
}

/** Shows the simple Markdown that the model writes: paragraphs, lists, bold and italic. */
export default function ReplyText({ text }: { text: string }) {
  const blocks: { type: 'p' | 'ol' | 'ul'; lines: string[] }[] = []
  let gap = true
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    if (!line) { gap = true; continue }
    const item = line.match(/^(?:(\d+)[.)]|[-*•])\s+(.*)$/)
    const type = item ? (item[1] ? 'ol' : 'ul') : 'p'
    const content = (item ? item[2] : line).replace(/^#{1,6}\s+/, '')
    const last = blocks[blocks.length - 1]
    if (last?.type === type && (type !== 'p' || !gap)) last.lines.push(content)
    else blocks.push({ type, lines: [content] })
    gap = false
  }
  return (
    <div className="flex max-w-[68ch] flex-col gap-4 text-[16.5px] leading-[1.65] [overflow-wrap:anywhere]">
      {blocks.map(({ type: Tag, lines }, i) => Tag === 'p'
        ? <p key={i}>{lines.map((l, j) => <span key={j}>{j > 0 && <br />}{inline(l)}</span>)}</p>
        : <Tag key={i} className={`flex flex-col gap-1.5 pl-6 ${Tag === 'ol' ? 'list-decimal' : 'list-disc'}`}>
            {lines.map((l, j) => <li key={j}>{inline(l)}</li>)}
          </Tag>)}
    </div>
  )
}
