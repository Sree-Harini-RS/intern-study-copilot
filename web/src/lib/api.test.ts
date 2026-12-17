import { afterEach, describe, expect, it, vi } from 'vitest'
import { RateLimitError, streamChat } from './api'
import type { ChatEvent } from './protocol'
import { sseResponse } from '../test-utils'

afterEach(() => vi.unstubAllGlobals())

describe('streamChat', () => {
  it('POSTs the request as JSON and yields typed events', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      sseResponse([
        ['start', { conversation_id: 'c1', trace_id: 't1' }],
        ['token', { text: 'Hello' }],
      ]),
    )
    vi.stubGlobal('fetch', fetchMock)
    const events: ChatEvent[] = []
    await streamChat({ student_id: 's1', message: 'hi' }, (e) => events.push(e))

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/chat')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ student_id: 's1', message: 'hi' })
    expect(events).toEqual([
      { event: 'start', data: { conversation_id: 'c1', trace_id: 't1' } },
      { event: 'token', data: { text: 'Hello' } },
    ])
  })

  it('throws RateLimitError on 429', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status: 429 })))
    await expect(streamChat({ student_id: 's1', message: 'hi' }, () => {})).rejects.toBeInstanceOf(RateLimitError)
  })
})
