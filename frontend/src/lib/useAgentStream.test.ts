import { afterEach, describe, expect, it, vi } from 'vitest'
import { streamAgent } from './useAgentStream'
import type { AgUiEvent } from './useAgentStream'

function sseBody(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk))
      }
      controller.close()
    },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('streamAgent', () => {
  it('parses one SSE frame per chunk and calls onEvent in order', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: sseBody([
        'event: state_update\ndata: {"type":"state_update","thread_id":"t1","tenant_id":"tenant-a","use_case":"nurse-triage"}\n\n',
        'event: message\ndata: {"type":"message","role":"assistant","content":"bonjour"}\n\n',
        'event: done\ndata: {"type":"done","interrupted":false}\n\n',
      ]),
    })
    vi.stubGlobal('fetch', fetchMock)

    const events: AgUiEvent[] = []
    await streamAgent('http://gateway', 'fake-token', { use_case: 'nurse-triage', message: 'x' }, (e) =>
      events.push(e),
    )

    expect(events.map((e) => e.type)).toEqual(['state_update', 'message', 'done'])
    expect(events[1]).toMatchObject({ content: 'bonjour' })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://gateway/agent/stream')
    expect(init.method).toBe('POST')
    expect(init.headers.Authorization).toBe('Bearer fake-token')
    expect(JSON.parse(init.body)).toMatchObject({ use_case: 'nurse-triage', message: 'x' })
  })

  it('splits multiple frames delivered in a single network chunk', async () => {
    const combined =
      'event: message\ndata: {"type":"message","role":"assistant","content":"un"}\n\n' +
      'event: message\ndata: {"type":"message","role":"assistant","content":"deux"}\n\n'

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, body: sseBody([combined]) }))

    const events: AgUiEvent[] = []
    await streamAgent('http://gateway', 'tok', { use_case: 'nurse-triage' }, (e) => events.push(e))

    expect(events).toHaveLength(2)
  })

  it('reassembles a single frame split across multiple network chunks', async () => {
    const full = 'event: message\ndata: {"type":"message","role":"assistant","content":"x"}\n\n'
    const splitPoint = 20 // arbitrary point in the middle of the frame

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        body: sseBody([full.slice(0, splitPoint), full.slice(splitPoint)]),
      }),
    )

    const events: AgUiEvent[] = []
    await streamAgent('http://gateway', 'tok', { use_case: 'nurse-triage' }, (e) => events.push(e))

    expect(events).toHaveLength(1)
    expect(events[0].type).toBe('message')
  })

  it('throws when the gateway responds with a non-2xx status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500, body: null }))

    await expect(streamAgent('http://gateway', 'tok', { use_case: 'nurse-triage' }, () => {})).rejects.toThrow(
      'HTTP 500',
    )
  })
})
