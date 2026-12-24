import {
  ChartColumn,
  ClipboardList,
  Ellipsis,
  House,
  ListChecks,
  Settings,
  Users,
  type LucideIcon,
} from 'lucide-react'

export interface Destination {
  to: string
  label: string
  icon: LucideIcon
}

const home: Destination = { to: '/', label: 'Home', icon: House }
const handoffs: Destination = { to: '/handoffs', label: 'Handoffs', icon: ClipboardList }
const patients: Destination = { to: '/patients', label: 'Patients', icon: Users }
const tasks: Destination = { to: '/tasks', label: 'My tasks', icon: ListChecks }
const missed: Destination = { to: '/missed-facts', label: 'Missed facts', icon: ChartColumn }
export const settings: Destination = { to: '/settings', label: 'Settings', icon: Settings }

/** The rail on wide screens. */
export const RAIL = [home, handoffs, patients, tasks, missed]

/** The bar at the bottom of a phone's screen, and what "More" leads to. */
export const TABS = [
  home,
  handoffs,
  { ...tasks, label: 'Tasks' },
  { to: '/more', label: 'More', icon: Ellipsis },
]
export const MORE = [patients, missed, settings]
