import { useEffect, useState } from 'react'
import { getTrace, listTraces } from '../lib/api'
import type { Trace, TraceSummary } from '../lib/protocol'

export default function Traces({ studentId }: { studentId: string }) {
  const [traces, setTraces] = useState<TraceSummary[]>()
  const [trace, setTrace] = useState<Trace>()
  const [error, setError] = useState<string>()

  // TODO(intern): add mentor filters (date range, tool name, failed calls only).
  useEffect(() => {
    let live = true
    setTraces(undefined)
    setTrace(undefined)
    setError(undefined)
    listTraces(studentId)
      .then((t) => live && setTraces(t))
      .catch((e: Error) => live && setError(e.message))
    return () => {
      live = false
    }
  }, [studentId])

  function open(id: string) {
    setError(undefined)
    getTrace(id).then(setTrace).catch((e: Error) => setError(e.message))
  }

  return (
    <section>
      <h1>Traces</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!traces && !error && <p className="muted">Loading…</p>}
      {traces?.length === 0 && <p className="muted">No traces yet for this student.</p>}
      <ul className="traces">
        {traces?.map((t) => (
          <li key={t.id}>
            <button type="button" onClick={() => open(t.id)} aria-pressed={trace?.id === t.id}>
              {t.id} {t.status ?? ''} {t.started_at ?? ''} {t.duration_ms != null ? `${t.duration_ms} ms` : ''}
            </button>
          </li>
        ))}
      </ul>
      {trace && (
        <article>
          <h2>Trace {trace.id}</h2>
          <h3>Model calls</h3>
          {trace.model_calls?.map((c, i) => (
            <details key={i} className="tool">
              <summary>
                Call {i + 1} {c.ms != null && `· ${c.ms} ms`}{' '}
                {c.usage?.prompt_tokens != null && `· ${c.usage.prompt_tokens}/${c.usage.completion_tokens ?? 0} tokens`}
              </summary>
              <pre>{JSON.stringify(c.messages, null, 2)}</pre>
              {c.output_text && <p>{c.output_text}</p>}
            </details>
          ))}
          <h3>Tool calls</h3>
          {trace.tool_calls?.length === 0 && <p className="muted">None.</p>}
          {trace.tool_calls?.map((c, i) => (
            <details key={i} className="tool">
              <summary>
                {c.name} {c.ok === undefined ? '' : c.ok ? '✓' : '✗'} {c.ms != null && `· ${c.ms} ms`}
              </summary>
              <pre>args: {JSON.stringify(c.args, null, 2)}</pre>
              <pre>result: {JSON.stringify(c.result, null, 2)}</pre>
            </details>
          ))}
        </article>
      )}
    </section>
  )
}
