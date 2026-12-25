import {
  ArrowLeftRight,
  ChartColumn,
  ClipboardList,
  Ellipsis,
  House,
  Hospital,
  ListChecks,
  Settings,
  Users,
  type LucideIcon,
} from 'lucide-react'
import type { User } from '../../types'
import { seesShifts } from '../../utils/permissions'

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
const shifts: Destination = { to: '/shifts', label: 'Shift handover', icon: ArrowLeftRight }
const wards: Destination = { to: '/wards', label: 'Wards', icon: Hospital }
export const settings: Destination = { to: '/settings', label: 'Settings', icon: Settings }

/** Shift handover for people in a ward and admins; wards for admins. */
const theirs = (user: User | null) => [
  ...(user && seesShifts(user) ? [shifts] : []),
  ...(user?.role === 'admin' ? [wards] : []),
]

/** The rail on wide screens. */
export const rail = (user: User | null) => [
  home,
  handoffs,
  ...theirs(user),
  patients,
  tasks,
  missed,
]

/** The bar at the bottom of a phone's screen, and what "More" leads to. */
export const TABS = [
  home,
  handoffs,
  { ...tasks, label: 'Tasks' },
  { to: '/more', label: 'More', icon: Ellipsis },
]
export const more = (user: User | null) => [...theirs(user), patients, missed, settings]
