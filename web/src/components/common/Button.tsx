import React from 'react'
import { buttonClass, type ButtonSize, type ButtonVariant } from '../../utils/ui'

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  isLoading?: boolean
  children: React.ReactNode
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  isLoading = false,
  disabled = false,
  type = 'button',
  className = '',
  children,
  ...props
}) => (
  <button
    {...props}
    type={type}
    className={`${buttonClass(variant, size)} ${className}`}
    disabled={isLoading || disabled}
    aria-busy={isLoading}
  >
    {isLoading ? 'Working...' : children}
  </button>
)
