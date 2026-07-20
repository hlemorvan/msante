import { useState } from 'react'
import { CopilotKit } from '@copilotkit/react-core'
import DynamicForm from './components/DynamicForm'
import { streamAgent } from './lib/useAgentStream'
import type { AgUiEvent, FormSchema } from './lib/useAgentStream'

const GATEWAY_URL = import.meta.env.VITE_GATEWAY_URL || 'http://localhost:8000'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  label?: string
}

function TriageAssistant() {
  const [tenantId, setTenantId] = useState('tenant-a')
  const [token, setToken] = useState('')
  const [threadId, setThreadId] = useState<string | undefined>(undefined)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [pendingForm, setPendingForm] = useState<FormSchema | null>(null)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [concluded, setConcluded] = useState(false)

  async function login() {
    const resp = await fetch(`${GATEWAY_URL}/dev/token?tenant_id=${tenantId}`)
    const data = await resp.json()
    setToken(data.access_token)
    setMessages([])
    setThreadId(undefined)
    setPendingForm(null)
    setConcluded(false)
  }

  function handleEvent(event: AgUiEvent) {
    switch (event.type) {
      case 'state_update':
        setThreadId(event.thread_id)
        break
      case 'message':
        setMessages((prev) => [...prev, { role: 'assistant', content: event.content, label: event.label }])
        break
      case 'tool_call': {
        const label = event.name === 'get_patient_summary' ? 'Patient record' : 'Proposed action'
        setMessages((prev) => [...prev, { role: 'assistant', content: `${label}: ${event.content}` }])
        break
      }
      case 'interrupt':
        setPendingForm(event.form_schema)
        break
      case 'done':
        setConcluded(!event.interrupted)
        break
    }
  }

  async function sendMessage() {
    if (!input.trim() || !token) return
    const text = input
    setMessages((prev) => [...prev, { role: 'user', content: text }])
    setInput('')
    setBusy(true)
    try {
      await streamAgent(GATEWAY_URL, token, { use_case: 'nurse-triage', thread_id: threadId, message: text }, handleEvent)
    } finally {
      setBusy(false)
    }
  }

  async function submitValidation(values: Record<string, string>) {
    if (!token || !threadId) return
    setPendingForm(null)
    setBusy(true)
    try {
      await streamAgent(GATEWAY_URL, token, { use_case: 'nurse-triage', thread_id: threadId, resume: values }, handleEvent)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center py-8 px-4">
      <div className="w-full max-w-2xl space-y-4">
        <h1 className="text-2xl font-bold text-gray-800">Nurse Triage Assistant</h1>

        <div className="flex items-center gap-2 bg-white rounded-lg border p-3">
          <label className="text-sm text-gray-600">Demo tenant:</label>
          <select
            data-testid="tenant-select"
            className="border rounded px-2 py-1"
            value={tenantId}
            onChange={(e) => setTenantId(e.target.value)}
          >
            <option value="tenant-a">tenant-a (north hospital)</option>
            <option value="tenant-b">tenant-b (south clinic)</option>
          </select>
          <button
            data-testid="login-button"
            onClick={login}
            className="bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700"
          >
            Log in (mock OIDC)
          </button>
          {token && (
            <span data-testid="auth-badge" className="text-xs text-green-700 ml-auto">
              Logged in as {tenantId}
            </span>
          )}
        </div>

        <div data-testid="chat-messages" className="bg-white rounded-lg border p-4 min-h-[300px] space-y-2">
          {messages.map((m, i) => (
            <div key={i} data-testid="chat-message" className={m.role === 'user' ? 'text-right' : 'text-left'}>
              <span
                className={
                  'inline-block px-3 py-2 rounded-lg max-w-[85%] ' +
                  (m.role === 'user' ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-800')
                }
              >
                {m.label && <span className="block text-xs opacity-70">{m.label}</span>}
                {m.content}
              </span>
            </div>
          ))}

          {pendingForm && <DynamicForm schema={pendingForm} onSubmit={submitValidation} />}
          {concluded && (
            <p data-testid="concluded" className="text-sm text-green-700 font-medium">
              Record concluded.
            </p>
          )}
          {messages.length === 0 && !pendingForm && (
            <p className="text-sm text-gray-400">Log in, then describe the patient's situation.</p>
          )}
        </div>

        <div className="flex gap-2">
          <input
            data-testid="message-input"
            className="flex-1 border rounded px-3 py-2"
            placeholder="Describe the patient's situation..."
            value={input}
            disabled={!token || busy || !!pendingForm}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
          />
          <button
            data-testid="send-button"
            onClick={sendMessage}
            disabled={!token || busy || !!pendingForm}
            className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-40"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  )
}

export default function App() {
  // The <CopilotKit> provider is the integration point for CopilotKit's
  // official LangGraph runtime bridge (see the README's "Product integration"
  // section for why this prototype hand-rolls the chat/SSE/dynamic-form
  // logic instead of wiring that full runtime here). Both showDevConsole
  // (error toasts/usage banner) and enableInspector (the floating inspector
  // widget + its promotional announcements banner) default to "on
  // localhost" -- explicitly off, since this prototype's own UI is the
  // thing being demoed.
  return (
    <CopilotKit runtimeUrl={`${GATEWAY_URL}/copilotkit`} showDevConsole={false} enableInspector={false}>
      <TriageAssistant />
    </CopilotKit>
  )
}
