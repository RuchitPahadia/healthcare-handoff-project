// Every page of study mode, in a file of its own. The server says which one is shown.
import React, { useMemo } from 'react'
import { Route, Routes } from 'react-router-dom'
import { errorStatus } from '../api/errors'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { CheckView, type CheckPlace } from '../pages/CheckPage'
import { NotFoundPage } from '../pages/NotFoundPage'
import { study, type Now } from './api'
import { Frame, StopButton } from './Frame'
import { Break, End, Ratings, Recall } from './Questions'
import { Accept, Read, Ready } from './Reading'
import { Start } from './Start'

const never = () => new Promise<never>(() => {})

/** null means that the server does not run in study mode. */
const load = () =>
  study.now().then(
    (now) => {
      if (now.screen !== 'CHECK') return now
      window.location.replace('/study/check')
      return never()
    },
    (error: unknown) => {
      if (errorStatus(error) === 404) return null
      throw error
    },
  )

const Present: React.FC<{ now: Now }> = ({ now }) => {
  switch (now.screen) {
    case 'START':
      return <Start now={now} />
    case 'READY':
      return <Ready now={now} />
    case 'READ':
      return <Read now={now} />
    case 'ACCEPT':
      return <Accept now={now} />
    case 'BREAK':
      return <Break now={now} />
    case 'RECALL':
      return <Recall now={now} />
    case 'RATINGS':
      return <Ratings now={now} />
    case 'END':
      return <End now={now} />
    default:
      return null
  }
}

const Session: React.FC = () => {
  const { data: now, error, isLoading } = useResource(load)
  // When a check opens or the session moves on in another tab, this one follows.
  useReloadOnCheck()

  if (now) return <Present now={now} />
  if (!isLoading && !error) return <NotFoundPage />
  return (
    <Frame title="Study">
      {isLoading ? <p>Loading...</p> : null}
      <ErrorMessage message={error} />
    </Frame>
  )
}

/** The app's own check page, with the study's calls behind it. */
const Check: React.FC = () => {
  const place = useMemo<CheckPlace>(() => {
    let step = 0
    return {
      get: () =>
        Promise.all([study.now(), study.getCheck()]).then(
          ([now, check]) => {
            if ('step' in now) step = now.step
            return check
          },
          (error: unknown) => {
            if (errorStatus(error) !== 409) throw error
            window.location.replace('/study')
            return never()
          },
        ),
      answer: study.answerCheck,
      reopen: () => study.reopenCheck(step),
      override: (_, reason) => study.override(step, reason),
      attemptsLeft: () =>
        study.now().then((now) => (now.screen === 'READ' ? now.attempts_left : null)),
      handoffPage: () => '/study',
      passed: { text: 'You have not accepted yet.', link: 'Go on to accept' },
      noneLeft: 'No attempts are left for this handoff. Use the emergency override to accept.',
      back: { to: '/study', label: 'Back to the study' },
    }
  }, [])
  return <CheckView place={place} extra={<StopButton />} />
}

const StudyPages: React.FC = () => (
  <Routes>
    <Route path="/" element={<Session />} />
    <Route path="/check" element={<Check />} />
    <Route path="*" element={<NotFoundPage />} />
  </Routes>
)

export default StudyPages
