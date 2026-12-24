// Severity, status and deadlines. Always an icon and a word, never colour alone.
import {
  AlarmClock,
  CheckCheck,
  Circle,
  CircleHelp,
  Clock,
  OctagonAlert,
  Pencil,
  ShieldAlert,
  Siren,
  TriangleAlert,
  UserCheck,
  type LucideIcon,
} from 'lucide-react'
import type { HandoffStatus, Severity as SeverityValue } from '../../types'
import { SEVERITY_LABELS, STATUS_LABELS } from '../../utils/format'
import { dueView, type DueTone } from '../../utils/time'

const ICON = { size: 20, 'aria-hidden': true, className: 'shrink-0' } as const
const SMALL_ICON = { size: 18, 'aria-hidden': true, className: 'shrink-0' } as const

const severities: Record<SeverityValue, { icon: LucideIcon; look: string }> = {
  UNSTABLE: { icon: OctagonAlert, look: 'border-unstable-solid bg-unstable-solid px-2.5 text-white' },
  WATCHER: { icon: TriangleAlert, look: 'border-watcher bg-watcher-tint px-2.5 text-watcher' },
  STABLE: { icon: Circle, look: 'border-transparent text-stable' },
}

/** Three weights: solid, tinted, plain. Also readable in black and white. */
export const Severity: React.FC<{ value: SeverityValue | null }> = ({ value }) => {
  const { icon: Icon, look } = value
    ? severities[value]
    : { icon: CircleHelp, look: 'border-transparent text-muted' }
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-tag border py-1 font-semibold whitespace-nowrap ${look}`}
    >
      <Icon {...ICON} />
      {value ? SEVERITY_LABELS[value] : 'Not recorded'}
    </span>
  )
}

const statuses: Record<HandoffStatus, LucideIcon> = {
  DRAFT: Pencil,
  PENDING_REVIEW: Clock,
  ACCEPTED: UserCheck,
  COMPLETED: CheckCheck,
  ESCALATED: Siren,
}

export const Status: React.FC<{ value: HandoffStatus }> = ({ value }) => {
  const Icon = statuses[value]
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-sm ${
        value === 'ESCALATED' ? 'font-semibold text-unstable' : 'text-muted'
      }`}
    >
      <Icon {...SMALL_ICON} />
      {STATUS_LABELS[value]}
    </span>
  )
}

/** Marks a handoff that was accepted without the check. */
export const OverrideTag: React.FC = () => (
  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-override">
    <ShieldAlert {...SMALL_ICON} />
    Accepted by emergency override
  </span>
)

const tones: Record<DueTone, string> = {
  late: 'font-semibold text-unstable',
  soon: 'font-semibold text-watcher',
  later: '',
}

/** For lists. On the handoff page it goes beside the full date, never instead of it. */
export const Due: React.FC<{
  value: string | null
  now: number
  /** The full date stands beside it: say something only when it is near or past. */
  beside?: boolean
}> = ({ value, now, beside }) => {
  if (!value) return beside ? null : <span className="text-muted">No deadline</span>
  const { tone, text } = dueView(value, now)
  if (beside && tone === 'later') return null
  return (
    <span className={`inline-flex items-center gap-1.5 ${tones[tone]}`}>
      <AlarmClock {...SMALL_ICON} />
      {text}
    </span>
  )
}
