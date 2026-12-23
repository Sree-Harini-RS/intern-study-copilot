import { useEffect, useState } from 'react'
import { getTrace, listTraces } from '../lib/api'
import type { TraceFilters } from '../lib/api'
import type { Trace, TraceSummary } from '../lib/protocol'

const TOOL_OPTIONS = [
  'get_today_plan',
  'get_progress',
  'get_test_result',
  'get_last_code_run',
  'list_mentor_slots',
  'book_mentor_slot',
  'explain_failed_test',
]

export default function Traces({ studentId }: { studentId: string }) {
  const [traces, setTraces] = useState<TraceSummary[]>()
  const [trace, setTrace] = useState<Trace>()
  const [error, setError] = useState<string>()
  const [filters, setFilters] = useState<TraceFilters>({})

  function load(f?: TraceFilters) {
    const active = f ?? filters
    setTraces(undefined)
    setTrace(undefined)
    setError(undefined)
    listTraces(studentId, active)
      .then(setTraces)
      .catch((e: Error) => setError(e.message))
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [studentId])

  function applyFilters(patch: Partial<TraceFilters>) {
    const next = { ...filters, ...patch }
    setFilters(next)
    load(next)
  }

  function clearFilters() {
    setFilters({})
    load({})
  }

  function open(id: string) {
    setError(undefined)
    getTrace(id).then(setTrace).catch((e: Error) => setError(e.message))
  }

  const hasFilters = filters.date_from || filters.date_to || filters.tool_name || filters.failed_only

  return (
    <section>
      <h1>Traces</h1>
      <div className="filters" role="search" aria-label="Trace filters">
        <label>
          From{' '}
          <input
            type="date"
            value={filters.date_from ?? ''}
            onChange={(e) => applyFilters({ date_from: e.target.value || undefined })}
          />
        </label>
        <label>
          To{' '}
          <input
            type="date"
            value={filters.date_to ?? ''}
            onChange={(e) => applyFilters({ date_to: e.target.value || undefined })}
          />
        </label>
        <label>
          Tool{' '}
          <select
            value={filters.tool_name ?? ''}
            onChange={(e) => applyFilters({ tool_name: e.target.value || undefined })}
          >
            <option value="">All tools</option>
            {TOOL_OPTIONS.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={filters.failed_only ?? false}
            onChange={(e) => applyFilters({ failed_only: e.target.checked || undefined })}
          />{' '}
          Failed only
        </label>
        {hasFilters && (
          <button type="button" onClick={clearFilters}>Clear filters</button>
        )}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!traces && !error && <p className="muted">Loading…</p>}
      {traces?.length === 0 && <p className="muted">No traces match these filters.</p>}
      <ul className="traces">
        {traces?.map((t) => (
          <li key={t.id}>
            <button type="button" onClick={() => open(t.id)} aria-pressed={trace?.id === t.id}>
              {t.id} {t.status ?? ''} {t.started_at ?? ''} {t.duration_ms != null ? `${t.duration_ms} ms` : ''}
              {t.has_failed_tool && ' ✗'}
              {t.tool_names && t.tool_names.length > 0 && ` [${t.tool_names.join(', ')}]`}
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
