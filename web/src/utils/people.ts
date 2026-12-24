import type { User } from '../types'

/**
 * A name as the server sends it. It tells namesakes apart, and the receiver check asks
 * about people in the same words, so it is shown unchanged.
 */
export const personName = (name: string | null | undefined) => name || 'Unknown'

/** Who is signed in. A session from before accounts had names knows only the address. */
export const ownName = (user: Pick<User, 'email'> & { display_name?: string }) =>
  user.display_name || user.email.split('@')[0]
