import React from 'react'
import { useNow } from '../../hooks/useNow'
import type { Handoff, User } from '../../types'
import { custodyView } from '../../utils/custody'
import { shortName } from '../../utils/people'

interface PersonProps {
  label: string
  id: string
  email: string | null
  user: User
  holds: boolean
}

/** The whole address too: the receiver check asks about people by address. */
const Person: React.FC<PersonProps> = ({ label, id, email, user, holds }) => (
  <div
    className={`custody-half relative min-w-0 px-3 py-3 sm:px-5 ${
      holds ? 'text-on-shell print:text-text' : ''
    }`}
  >
    <p className="text-sm">{label}</p>
    <p className="font-semibold wrap-anywhere sm:text-lg">
      {shortName(email)}
      {id === user.id && ' (you)'}
    </p>
    {/* On a phone the line breaks before the @; the text stays as it is. */}
    <p className="text-sm wrap-anywhere">
      {email && (
        <>
          {email.split('@')[0]}
          <wbr />@{email.split('@')[1]}
        </>
      )}
    </p>
  </div>
)

/**
 * Who is responsible for the patient now: the filled half. It slides across when the
 * receiver accepts, and is the only thing in the app that moves by itself.
 */
export const CustodyBar: React.FC<{ handoff: Handoff; user: User }> = ({ handoff, user }) => {
  const view = custodyView(handoff, useNow())

  if (view.kind === 'other') {
    return (
      <section aria-label="Who is responsible" className="rounded-panel bg-holder print:border">
        <Person
          label={view.label}
          id={handoff.responsible_id}
          email={handoff.responsible_email}
          user={user}
          holds
        />
      </section>
    )
  }

  return (
    <section
      aria-label="Who is responsible"
      className="relative grid grid-cols-2 rounded-panel border border-dashed border-control bg-surface"
    >
      <div
        aria-hidden="true"
        className={`custody-fill absolute -inset-y-px -left-px w-[calc(50%+1px)] rounded-panel bg-holder print:hidden ${
          view.holder === 'receiver' ? 'translate-x-full' : ''
        }`}
      />
      <Person
        label={view.sender}
        id={handoff.created_by}
        email={handoff.created_by_email}
        user={user}
        holds={view.holder === 'sender'}
      />
      <Person
        label={view.receiver}
        id={handoff.assigned_to}
        email={handoff.assigned_to_email}
        user={user}
        holds={view.holder === 'receiver'}
      />
    </section>
  )
}
