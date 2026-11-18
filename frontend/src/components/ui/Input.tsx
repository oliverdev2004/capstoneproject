import { useId, type ComponentProps, type ReactNode } from 'react'

import { inputClass } from '../../lib/formStyles'
import { Field } from './Field'

interface InputProps extends ComponentProps<'input'> {
  label: ReactNode
  // Shown under the field in red, and marks the field invalid.
  error?: string
  hint?: ReactNode
  // Classes for the wrapper around label, input and messages.
  containerClassName?: string
}

// A labelled text input. Spread react-hook-form's register() into it:
//   <Input label="Full name" required error={errors.full_name?.message} {...register('full_name')} />
// `required` only adds the * marker and aria-required here; the forms use noValidate,
// so validation stays in react-hook-form's rules.
export function Input({
  label,
  error,
  hint,
  required,
  id,
  containerClassName,
  className = '',
  ...props
}: InputProps) {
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
      {(control) => <input {...control} className={`${inputClass} ${className}`} {...props} />}
    </Field>
  )
}
