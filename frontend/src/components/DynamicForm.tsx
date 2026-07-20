import { useState } from 'react'
import type { FormSchema } from '../lib/useAgentStream'

/**
 * Generic, schema-driven form renderer (A2UI spirit): the agent sends a
 * JSON description of the fields it needs validated, and this component
 * interprets it at render time. Nothing here is hardcoded to the nurse
 * triage use case — a different agent sending a different `fields` array
 * renders correctly with no frontend change.
 */
interface Props {
  schema: FormSchema
  onSubmit: (values: Record<string, string>) => void
}

export default function DynamicForm({ schema, onSubmit }: Props) {
  const [values, setValues] = useState<Record<string, string>>({})

  const setField = (name: string, value: string) =>
    setValues((prev) => ({ ...prev, [name]: value }))

  return (
    <form
      data-testid="validation-form"
      className="border border-amber-400 bg-amber-50 rounded-lg p-4 space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit(values)
      }}
    >
      <div>
        <p className="font-semibold text-amber-900">{schema.title}</p>
        {schema.description && <p className="text-sm text-amber-800">{schema.description}</p>}
      </div>

      {schema.fields.map((field) => (
        <div key={field.name} className="flex flex-col gap-1">
          <label className="text-sm font-medium text-gray-700">{field.label}</label>
          {field.type === 'select' ? (
            <select
              data-testid={`form-field-${field.name}`}
              className="border rounded px-2 py-1"
              value={values[field.name] ?? ''}
              onChange={(e) => setField(field.name, e.target.value)}
              required
            >
              <option value="" disabled>
                --
              </option>
              {field.options?.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          ) : (
            <input
              data-testid={`form-field-${field.name}`}
              className="border rounded px-2 py-1"
              type="text"
              value={values[field.name] ?? ''}
              onChange={(e) => setField(field.name, e.target.value)}
            />
          )}
        </div>
      ))}

      <button
        type="submit"
        data-testid="form-submit"
        className="bg-amber-600 text-white px-4 py-2 rounded hover:bg-amber-700"
      >
        {schema.submit_label}
      </button>
    </form>
  )
}
