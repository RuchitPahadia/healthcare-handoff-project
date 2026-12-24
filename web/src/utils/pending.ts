// Work that must reach the server before the session ends: a draft saves itself in the
// background, and logging out takes away the right to do so.
let work: Promise<unknown> = Promise.resolve()

export const setPendingWork = (promise: Promise<unknown>) => {
  work = promise
}

/** Resolves when that work is done, or after 5 seconds: logging out must always be possible. */
export const pendingWork = () =>
  Promise.race([work, new Promise((resolve) => setTimeout(resolve, 5000))])
