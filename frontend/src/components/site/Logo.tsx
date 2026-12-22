import { Link } from 'react-router-dom'

export default function Logo() {
  return (
    <Link to="/" className="text-[22px] font-semibold tracking-[-.035em]">
      AgentDesk<sup className="text-[10px] font-medium">°</sup>
    </Link>
  )
}
