/**
 * The part of an address before the @, until the server stores names. Where the
 * receiver check can ask about a person, the page also shows the whole address,
 * because the check uses it.
 */
export const shortName = (email: string | null | undefined) => email?.split('@')[0] || 'Unknown'
