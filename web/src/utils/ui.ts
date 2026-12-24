// Class names shared by a button and a link that looks like one.

export type ButtonVariant = 'primary' | 'secondary' | 'override'
export type ButtonSize = 'sm' | 'md'

// One filled button per view. The override is outlined in purple. Nothing is red or green.
const variants: Record<ButtonVariant, string> = {
  primary:
    'border-accent bg-accent text-on-accent enabled:hover:border-accent-strong enabled:hover:bg-accent-strong [a&]:hover:border-accent-strong [a&]:hover:bg-accent-strong',
  secondary: 'border-control bg-surface text-text enabled:hover:bg-bg [a&]:hover:bg-bg',
  override: 'border-override bg-surface text-override enabled:hover:bg-override-tint',
}

const sizes: Record<ButtonSize, string> = {
  sm: 'px-3 text-sm',
  md: 'px-4',
}

export const buttonClass = (variant: ButtonVariant = 'primary', size: ButtonSize = 'md') =>
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-control border py-2 text-center font-semibold no-underline disabled:cursor-not-allowed disabled:border-line disabled:bg-bg disabled:text-muted ${variants[variant]} ${sizes[size]}`
