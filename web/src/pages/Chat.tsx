import { useState } from 'react'
import { streamChat } from '../lib/api'
import type { ChatEvent, ChatRequest, Usage } from '../lib/protocol'

interface ToolLine {
  id: string
  name: string
  args: Record<string, unknown>
  result?: { ok: boolean; summary: string }
}
interface Msg {
  role: 'user' | 'assistant'
  text: string
  tools: ToolLine[]
}
interface Pending {
  id: string
  action: string
  summary: string
}

export default function Chat({ studentId }: { studentId: string }) {
  const [messages, setMessages] = useState<Msg[]>([])
  const [conversationId, setConversationId] = useState<string>()
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string>()
  const [usage, setUsage] = useState<Usage>()
  const [pending, setPending] = useState<Pending>()

  // Applies one event to the last (assistant) message. Add a case here for a new event type.
  function handle(e: ChatEvent) {
    const patch = (f: (m: Msg) => Msg) =>
      setMessages((all) => [...all.slice(0, -1), f(all[all.length - 1])])
    switch (e.event) {
      case 'start':
        setConversationId(e.data.conversation_id)
        break
      case 'token':
        // TODO(intern): render the answer as markdown instead of plain text.
        patch((m) => ({ ...m, text: m.text + e.data.text }))
        break
      case 'tool_call':
        patch((m) => ({ ...m, tools: [...m.tools, { id: e.data.id, name: e.data.name, args: e.data.args }] }))
        break
      case 'tool_result':
        patch((m) => ({
          ...m,
          tools: m.tools.map((t) =>
            t.id === e.data.id ? { ...t, result: { ok: e.data.ok, summary: e.data.summary } } : t,
          ),
        }))
        break
      case 'confirm':
        setPending(e.data)
        break
      case 'done':
        setUsage(e.data.usage)
        break
      case 'error':
        setError(e.data.message)
        break
    }
  }

  async function send(req: Pick<ChatRequest, 'message' | 'confirm'>, newTurn: boolean) {
    setError(undefined)
    setPending(undefined)
    setStreaming(true)
    // A confirm reply continues the last assistant message; a new message starts a fresh turn.
    if (newTurn) {
      setMessages((all) => [
        ...all,
        { role: 'user', text: req.message, tools: [] },
        { role: 'assistant', text: '', tools: [] },
      ])
    }
    try {
      await streamChat({ ...req, student_id: studentId, conversation_id: conversationId }, handle)
    } catch (err) {
      // TODO(intern): add a Retry button that re-sends the last request after an error.
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setStreaming(false)
    }
  }

  function submit(ev: React.FormEvent) {
    ev.preventDefault()
    const message = input.trim()
    if (!message || streaming) return
    setInput('')
    void send({ message }, true)
  }

  function reply(approved: boolean) {
    if (!pending) return
    void send({ message: '', confirm: { id: pending.id, approved } }, false)
  }

  function reset() {
    setMessages([])
    setConversationId(undefined)
    setPending(undefined)
    setUsage(undefined)
    setError(undefined)
  }

  return (
    <section className="chat">
      <div className="row">
        <h1>Chat</h1>
        <button type="button" onClick={reset} disabled={streaming}>New conversation</button>
      </div>
      {/* TODO(intern): keep the list scrolled to the bottom while streaming, unless the user scrolled up. */}
      <ol className="messages" aria-live="polite">
        {messages.length === 0 && <li className="muted">Ask your study copilot something.</li>}
        {messages.map((m, i) => (
          <li key={i} className={m.role}>
            {m.tools.map((t) => (
              <details key={t.id} className="tool">
                <summary>
                  {t.name} {t.result ? (t.result.ok ? '✓' : '✗') : '…'}
                </summary>
                <pre>{JSON.stringify(t.args, null, 2)}</pre>
                {t.result && <p>{t.result.summary}</p>}
              </details>
            ))}
            {m.text && <p>{m.text}</p>}
          </li>
        ))}
      </ol>
      {pending && (
        <div className="card" role="group" aria-label="Confirm action">
          <strong>{pending.action}</strong>
          <p>{pending.summary}</p>
          <button type="button" onClick={() => reply(true)} disabled={streaming}>Approve</button>{' '}
          <button type="button" onClick={() => reply(false)} disabled={streaming}>Cancel</button>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {usage && (
        <p className="muted">
          {usage.prompt_tokens} prompt + {usage.completion_tokens} completion tokens, ${usage.cost_usd.toFixed(4)}
        </p>
      )}
      <form onSubmit={submit} className="row">
        <input
          aria-label="Message"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          placeholder="Type a message"
        />
        <button type="submit" disabled={streaming || !input.trim()}>Send</button>
      </form>
    </section>
  )
}
