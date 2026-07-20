import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import DynamicForm from './DynamicForm'
import type { FormSchema } from '../lib/useAgentStream'

const schema: FormSchema = {
  title: 'Nurse validation required',
  description: 'Refer to the emergency room.',
  fields: [
    { name: 'decision', label: 'Decision', type: 'select', options: ['approve', 'modify', 'reject'] },
    { name: 'comment', label: 'Comment', type: 'text' },
  ],
  submit_label: 'Submit',
}

describe('DynamicForm', () => {
  it('renders every field described by the schema', () => {
    render(<DynamicForm schema={schema} onSubmit={() => {}} />)

    expect(screen.getByText('Nurse validation required')).toBeInTheDocument()
    expect(screen.getByText('Refer to the emergency room.')).toBeInTheDocument()
    expect(screen.getByTestId('form-field-decision')).toBeInTheDocument()
    expect(screen.getByTestId('form-field-comment')).toBeInTheDocument()
    expect(screen.getByTestId('form-submit')).toHaveTextContent('Submit')
  })

  it('calls onSubmit with the values entered by the user', () => {
    const onSubmit = vi.fn()
    render(<DynamicForm schema={schema} onSubmit={onSubmit} />)

    fireEvent.change(screen.getByTestId('form-field-decision'), { target: { value: 'approve' } })
    fireEvent.change(screen.getByTestId('form-field-comment'), { target: { value: 'Nothing to report' } })
    fireEvent.click(screen.getByTestId('form-submit'))

    expect(onSubmit).toHaveBeenCalledWith({ decision: 'approve', comment: 'Nothing to report' })
  })

  it('renders a schema with entirely different field names with no code change (A2UI spirit)', () => {
    const otherSchema: FormSchema = {
      title: 'Another form',
      fields: [{ name: 'custom_field', label: 'Custom field', type: 'text' }],
      submit_label: 'Send',
    }
    render(<DynamicForm schema={otherSchema} onSubmit={() => {}} />)

    expect(screen.getByTestId('form-field-custom_field')).toBeInTheDocument()
    expect(screen.queryByTestId('form-field-decision')).not.toBeInTheDocument()
  })
})
