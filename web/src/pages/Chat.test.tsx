import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import Chat from './Chat'
import { sseResponse } from '../test-utils'

afterEach(() => vi.unstubAllGlobals())

it('shows the confirmation card and sends the approval with the same conversation', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      sseResponse([
        ['start', { conversation_id: 'c1', trace_id: 't1' }],
        ['tool_call', { id: 'k1', name: 'get_progress', args: {} }],
        ['tool_result', { id: 'k1', name: 'get_progress', ok: true, summary: 'ok' }],
        ['confirm', { id: 'a1', action: 'Book mentor', summary: 'Book Friday 10:00' }],
      ]),
    )
    .mockResolvedValueOnce(
      sseResponse([
        ['token', { text: 'Booked!' }],
        ['done', { trace_id: 't2', usage: { prompt_tokens: 10, completion_tokens: 5, cost_usd: 0.001 } }],
      ]),
    )
  vi.stubGlobal('fetch', fetchMock)

  render(<Chat studentId="s1" />)
  await userEvent.type(screen.getByLabelText('Message'), 'book me a mentor')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))

  expect(await screen.findByText('Book Friday 10:00')).toBeInTheDocument()
  expect(screen.getByText(/get_progress/)).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(await screen.findByText('Booked!')).toBeInTheDocument()
  expect(screen.queryByText('Book Friday 10:00')).not.toBeInTheDocument()
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toMatchObject({
    conversation_id: 'c1',
    confirm: { id: 'a1', approved: true },
  })
  expect(screen.getByText(/10 prompt/)).toBeInTheDocument()
})
