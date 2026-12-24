import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { useAuth } from '../../hooks/useAuth'
import type { DemoPerson } from '../../types'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'

/** A button for each demo person, if the server offers them. Otherwise nothing at all. */
export const DemoSignIn: React.FC = () => {
  const [people, setPeople] = useState<DemoPerson[]>([])
  const [signingIn, setSigningIn] = useState('')
  const [error, setError] = useState('')
  const { login } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    api.demoPeople().then(
      (answer) => setPeople(answer.items ?? []),
      () => {},
    )
  }, [])

  if (people.length === 0) return null

  const signIn = async (email: string) => {
    setSigningIn(email)
    setError('')
    try {
      const response = await api.demoSignIn(email)
      login(response.access_token, response.user)
      navigate('/')
    } catch (err) {
      setError(errorMessage(err))
      setSigningIn('')
    }
  }

  return (
    <section aria-labelledby="demo-title" className="mt-4 space-y-3 border-t border-line pt-4">
      <h2 id="demo-title" className="text-lg">
        Demo sign-in
      </h2>
      <p className="text-sm text-muted">Exists only in the demo on this computer.</p>
      <ErrorMessage message={error} />
      <ul className="space-y-2">
        {people.map((person) => (
          <li key={person.email}>
            <Button
              variant="secondary"
              className="w-full flex-wrap"
              isLoading={signingIn === person.email}
              disabled={!!signingIn}
              onClick={() => void signIn(person.email)}
            >
              {/* One run of text, so that it is read as it is seen. */}
              <span className="break-words">
                {person.name}, <span className="font-normal text-muted">{person.role}</span>
              </span>
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}
