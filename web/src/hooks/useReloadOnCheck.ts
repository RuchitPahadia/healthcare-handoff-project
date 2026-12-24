import { useEffect } from 'react'

const CHANNEL = 'check-started'

/**
 * Tell the other tabs that a check is open here. Not which one: they ask the server.
 * Only for the check page, which does not listen: the message also reaches its own tab.
 */
export function announceCheck() {
  const channel = new BroadcastChannel(CHANNEL)
  channel.postMessage(null)
  channel.close()
}

/**
 * For every page that shows what handoffs say, except the page of a draft, where a reload
 * could lose what is being typed. When a check opens in another tab this one is loaded
 * again, and the server then hides what the check is about.
 */
export function useReloadOnCheck(on = true) {
  useEffect(() => {
    if (!on) return
    const channel = new BroadcastChannel(CHANNEL)
    channel.onmessage = () => window.location.reload()
    return () => channel.close()
  }, [on])
}
