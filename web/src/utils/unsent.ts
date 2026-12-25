/** A text box under `root` that holds something nobody has sent, or undefined. */
export const unsentBox = (root: Element, selector = 'textarea') =>
  [...root.querySelectorAll<HTMLTextAreaElement>(selector)].find((box) => box.value.trim())

export const UNSENT = 'Something you typed here is not sent yet. Send it or clear it first.'
