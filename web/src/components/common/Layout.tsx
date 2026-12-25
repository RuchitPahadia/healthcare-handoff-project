// The frame around every page except sign-in and the receiver check: a rail on wide
// screens, a bar at the top and one at the bottom on phones.
import React, { useEffect } from 'react'
import { ArrowLeft, LogOut } from 'lucide-react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useLogout } from '../../hooks/useLogout'
import { ownName } from '../../utils/people'
import { more, rail, settings, TABS } from './navigation'
import { ShortcutHelp } from './ShortcutHelp'

interface LayoutProps {
  /** For the browser tab. Never a patient's name: it stays in the browser's history. */
  title: string
  children: React.ReactNode
  /** Where the arrow at the top of a phone's screen leads. */
  back?: { to: string; label: string }
  /** Full width above the page, such as the patient line. It may be sticky. */
  banner?: React.ReactNode
  /** Takes the place of the bottom bar on phones: the page's main action. */
  actionBar?: React.ReactNode
  /** The part of the app this page belongs to, where its address does not say. */
  section?: string
  /** For lists: they show handoffs whose receiver has not passed the check yet. */
  noPrint?: boolean
}

export const Footer: React.FC = () => (
  <footer className="px-4 py-4 text-center text-sm text-muted print:hidden">
    Research prototype. Synthetic data only. Not for clinical use.
  </footer>
)

const railLink =
  'flex min-h-11 items-center gap-3 rounded-control px-3 py-2 hover:bg-shell-current aria-[current=page]:bg-shell-current aria-[current=page]:font-semibold'

/** Lit for its own addresses, or, on a page of another part, for that part. */
const NavItem: React.FC<{
  to: string
  section?: string
  className: string
  children: React.ReactNode
}> = ({ to, section, className, children }) =>
  section ? (
    <Link to={to} className={className} aria-current={to === section ? 'page' : undefined}>
      {children}
    </Link>
  ) : (
    <NavLink to={to} end={to === '/'} className={className}>
      {children}
    </NavLink>
  )

export const Layout: React.FC<LayoutProps> = ({
  title,
  children,
  back,
  banner,
  actionBar,
  section,
  noPrint,
}) => {
  const { user } = useAuth()
  const logout = useLogout()
  const { pathname } = useLocation()

  useEffect(() => {
    document.title = `${title}, HandoffPro`
  }, [title])

  // Pages reached through "More" light it up.
  const inMore = more(user).some(({ to }) => (section ?? pathname).startsWith(to))

  return (
    <div className="flex min-h-dvh flex-col lg:grid lg:grid-cols-[13rem_minmax(0,1fr)]">
      <nav
        aria-label="Main"
        className="on-shell sticky top-0 hidden h-dvh flex-col gap-1 overflow-y-auto bg-shell px-3 py-5 text-on-shell lg:flex print:hidden"
      >
        <p className="px-3 pb-4 text-lg font-semibold">
          HandoffPro
          <span className="block text-sm font-normal">Synthetic data only</span>
        </p>
        {rail(user).map(({ to, label, icon: Icon }) => (
          <NavItem key={to} to={to} section={section} className={railLink}>
            <Icon size={20} aria-hidden="true" /> {label}
          </NavItem>
        ))}
        <div className="mt-auto space-y-1 pt-6">
          <NavLink to={settings.to} className={railLink}>
            <settings.icon size={20} aria-hidden="true" /> {settings.label}
          </NavLink>
          <button type="button" onClick={() => void logout()} className={`${railLink} w-full`}>
            <LogOut size={20} aria-hidden="true" /> Log out
          </button>
          {user && (
            <p className="px-3 pt-2 text-sm">
              <span className="block truncate font-semibold" title={user.email}>
                {ownName(user)}
              </span>
              <span className="block first-letter:uppercase">{user.role}</span>
            </p>
          )}
        </div>
      </nav>

      <header className="on-shell flex min-h-13 items-center justify-between gap-4 bg-shell px-4 py-1 text-on-shell lg:hidden print:hidden">
        {back ? (
          <Link to={back.to} className="flex min-h-11 items-center gap-2 font-semibold">
            <ArrowLeft size={20} aria-hidden="true" /> {back.label}
          </Link>
        ) : (
          <p className="font-semibold">HandoffPro</p>
        )}
        <p className="text-sm">Synthetic data only</p>
      </header>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1">
          {banner}
          <div
            className={`max-w-6xl px-4 py-5 sm:px-6 lg:px-8 lg:py-7 print:p-0 ${
              noPrint ? 'print:hidden' : ''
            }`}
          >
            {children}
          </div>
          {noPrint && (
            <p className="hidden print:block">
              Lists are not printed. To print a handoff that you sent or accepted, open it.
            </p>
          )}
        </main>
        <Footer />
      </div>

      {actionBar ? (
        <div className="sticky bottom-0 z-30 border-t border-line bg-surface px-4 py-2 lg:hidden print:hidden">
          {actionBar}
        </div>
      ) : (
        <nav
          aria-label="Main"
          className="on-shell sticky bottom-0 z-30 grid grid-cols-4 bg-shell p-1 text-on-shell lg:hidden print:hidden"
        >
          {TABS.map(({ to, label, icon: Icon }) => (
            <NavItem
              key={to}
              to={to}
              section={section}
              className={`flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-control text-sm aria-[current=page]:bg-shell-current aria-[current=page]:font-semibold ${
                to === '/more' && inMore ? 'bg-shell-current font-semibold' : ''
              }`}
            >
              <Icon size={20} aria-hidden="true" /> {label}
            </NavItem>
          ))}
        </nav>
      )}
      <ShortcutHelp />
    </div>
  )
}
