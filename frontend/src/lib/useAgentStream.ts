/**
 * Manual SSE-over-fetch client for the gateway's /agent/stream endpoint.
 *
 * Native EventSource can't send a POST body or an Authorization header, so
 * this reads the fetch Response's ReadableStream directly and splits it on
 * blank-line-terminated "event: X\ndata: {...}" frames — the same framing
 * the gateway writes in agui.py's sse_format().
 */

export interface FormField {
  name: string
  label: string
  type: 'select' | 'text'
  options?: string[]
}

export interface FormSchema {
  title: string
  description?: string
  fields: FormField[]
  submit_label: string
}

export type AgUiEvent =
  | { type: 'state_update'; thread_id: string; tenant_id: string; use_case: string }
  | { type: 'message'; role: string; content: string; label?: string }
  | { type: 'tool_call'; name: string; content: string }
  | { type: 'interrupt'; form_schema: FormSchema }
  | { type: 'done'; interrupted: boolean }

async function* parseSSE(response: Response): AsyncGenerator<AgUiEvent> {
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let sepIndex: number
    while ((sepIndex = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, sepIndex)
      buffer = buffer.slice(sepIndex + 2)
      const dataLine = frame.split('\n').find((line) => line.startsWith('data: '))
      if (dataLine) {
        yield JSON.parse(dataLine.slice('data: '.length)) as AgUiEvent
      }
    }
  }
}

export interface StreamAgentBody {
  use_case: string
  thread_id?: string
  message?: string
  resume?: Record<string, string>
}

export async function streamAgent(
  gatewayUrl: string,
  token: string,
  body: StreamAgentBody,
  onEvent: (event: AgUiEvent) => void,
): Promise<void> {
  const response = await fetch(`${gatewayUrl}/agent/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  })

  if (!response.ok || !response.body) {
    throw new Error(`agent/stream failed: HTTP ${response.status}`)
  }

  for await (const event of parseSSE(response)) {
    onEvent(event)
  }
}
