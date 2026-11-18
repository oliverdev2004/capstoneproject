import { useId, type ComponentProps, type ReactNode } from 'react'

import { inputClass } from '../../lib/formStyles'
import { Field } from './Field'

interface SelectProps extends ComponentProps<'select'> {
  label: ReactNode
  error?: string
  hint?: ReactNode
  // Adds a first, empty option such as "Choose…".
  placeholder?: string
  containerClassName?: string
}

// A labelled select. Pass the options as children, and spread register() into it like
// Input.
export function Select({
  label,
  error,
  hint,
  required,
  placeholder,
  id,
  containerClassName,
  className = '',
  children,
  ...props
}: SelectProps) {
  const autoId = useId()
  return (
    <Field
      id={id ?? autoId}
      label={label}
      required={required}
      hint={hint}
      error={error}
      className={containerClassName}
    >
      {(control) => (
        <select {...control} className={`${inputClass} ${className}`} {...props}>
          {placeholder !== undefined && <option value="">{placeholder}</option>}
          {children}
        </select>
      )}
    </Field>
  )
}
