import { describe, expect, it } from 'vitest'
import { createSseParser, type SseFrame } from './sse'

function parse(chunks: string[]): SseFrame[] {
  const frames: SseFrame[] = []
  const p = createSseParser((f) => frames.push(f))
  chunks.forEach((c) => p.push(c))
  p.flush()
  return frames
}

describe('sse parser', () => {
  it('reads event names and data', () => {
    expect(parse(['event: token\ndata: {"text":"hi"}\n\n'])).toEqual([{ event: 'token', data: '{"text":"hi"}' }])
  })
  it('handles frames split across chunks', () => {
    expect(parse(['event: tok', 'en\ndata: {"a"', ':1}\n', '\nevent: done\ndata: {}\n\n'])).toEqual([
      { event: 'token', data: '{"a":1}' },
      { event: 'done', data: '{}' },
    ])
  })
  it('joins multi-line data with newlines', () => {
    expect(parse(['event: x\ndata: one\ndata: two\n\n'])[0].data).toBe('one\ntwo')
  })
  it('defaults the event name, skips comments, handles CRLF', () => {
    expect(parse([': ping\r\n\r\ndata: a\r\n\r\n'])).toEqual([{ event: 'message', data: 'a' }])
  })
  it('flushes a final frame with no trailing blank line', () => {
    expect(parse(['event: done\ndata: {}'])).toEqual([{ event: 'done', data: '{}' }])
  })
})
