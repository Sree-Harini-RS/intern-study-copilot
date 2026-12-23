import type {
  ChatEvent,
  ChatRequest,
  Conversation,
  ConversationSummary,
  Trace,
  TraceSummary,
} from './protocol'
import { createSseParser } from './sse'

export class RateLimitError extends Error {
  constructor() {
    super('Daily limit reached. Try again tomorrow.')
  }
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`Request failed (${res.status})`)
  return (await res.json()) as T
}

// POSTs a chat turn and calls onEvent for every SSE event until the stream ends.
// TODO(intern): accept an AbortSignal so a Stop button can cancel a streaming answer.
export async function streamChat(req: ChatRequest, onEvent: (e: ChatEvent) => void): Promise<void> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(req),
  })
  if (res.status === 429) throw new RateLimitError()
  if (!res.ok || !res.body) throw new Error(`Request failed (${res.status})`)

  const parser = createSseParser((frame) => {
    try {
      onEvent({ event: frame.event, data: JSON.parse(frame.data) } as ChatEvent)
    } catch {
      // ignore frames that are not valid JSON
    }
  })
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    parser.push(value)
  }
  parser.flush()
}

export const listConversations = (studentId: string) =>
  getJson<ConversationSummary[]>(`/api/students/${encodeURIComponent(studentId)}/conversations`)

export const getConversation = (id: string) =>
  getJson<Conversation>(`/api/conversations/${encodeURIComponent(id)}`)

export interface TraceFilters {
  date_from?: string
  date_to?: string
  tool_name?: string
  failed_only?: boolean
}

export function listTraces(studentId: string, filters?: TraceFilters): Promise<TraceSummary[]> {
  const params = new URLSearchParams({ student_id: studentId })
  if (filters?.date_from) params.set('date_from', filters.date_from)
  if (filters?.date_to) params.set('date_to', filters.date_to)
  if (filters?.tool_name) params.set('tool_name', filters.tool_name)
  if (filters?.failed_only) params.set('failed_only', 'true')
  return getJson<TraceSummary[]>(`/api/traces?${params}`)
}

export const getTrace = (id: string) => getJson<Trace>(`/api/traces/${encodeURIComponent(id)}`)
