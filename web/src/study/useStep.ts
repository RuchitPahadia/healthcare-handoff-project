// One write of the study, and going on to the step the session is at.
import { useRef, useState } from 'react'
import { errorCode, errorMessage } from '../api/errors'
import { announceCheck } from '../hooks/useReloadOnCheck'

/**
 * On to the present step with a full page load: nothing of the last one stays in memory.
 * Other tabs load again as well, so none keeps a handoff on screen.
 */
export function goOn() {
  announceCheck()
  window.location.replace('/study')
}

/**
 * One write, then on to the next step. The button stays off until the new page is there.
 * `send` resolves to the error to show, or ''.
 */
export function useStep() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const running = useRef(false)

  const send = async (request: () => Promise<unknown>, after = goOn) => {
    if (running.current) return ''
    running.current = true
    setBusy(true)
    setError('')
    try {
      await request()
      after()
      return ''
    } catch (err) {
      // Done in another tab already: show where the session is now.
      if (errorCode(err) === 'NOT_THIS_STEP') goOn()
      const failure = errorMessage(err)
      setError(failure)
      setBusy(false)
      running.current = false
      return failure
    }
  }
  return { send, busy, error }
}
