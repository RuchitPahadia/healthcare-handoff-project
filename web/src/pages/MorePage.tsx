import React from 'react'
import { LogOut } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Layout } from '../components/common/Layout'
import { more } from '../components/common/navigation'
import { PageHeading } from '../components/common/PageHeading'
import { useAuth } from '../hooks/useAuth'
import { useLogout } from '../hooks/useLogout'
import { ownName } from '../utils/people'

const entry = 'row flex min-h-14 w-full items-center gap-3 text-left font-semibold hover:bg-bg'

/** On phones: the places that do not fit in the bottom bar. */
export const MorePage: React.FC = () => {
  const { user } = useAuth()
  const logout = useLogout()

  return (
    <Layout title="More">
      <PageHeading>More</PageHeading>
      <p className="mt-1 break-words text-muted">
        Signed in as {user && ownName(user)}, {user?.role} ({user?.email}).
      </p>
      <ul className="rows mt-6 max-w-xl">
        {more(user).map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <Link to={to} className={entry}>
              <Icon size={20} aria-hidden="true" /> {label}
            </Link>
          </li>
        ))}
        <li>
          <button type="button" onClick={() => void logout()} className={entry}>
            <LogOut size={20} aria-hidden="true" /> Log out
          </button>
        </li>
      </ul>
    </Layout>
  )
}
