# Contract

The page (`web/`) is built against exactly this. Change it only with the lead.

## POST /api/chat
Body: `{student_id: string, conversation_id?: string, message: string, confirm?: {id: string, approved: boolean}}`
`message` is required unless `confirm` is set; a `confirm` needs the `conversation_id`. Ids match
`[A-Za-z0-9_.-]{1,64}`, `message` is at most 4000 characters. Validation failure: 422.
Response: `text/event-stream`, each event `event: <name>` plus a JSON `data:`.

| event | data | notes |
|---|---|---|
| `start` | `{conversation_id, trace_id}` | first event of every turn |
| `token` | `{text}` | assistant text, streamed; concatenate |
| `tool_call` | `{id, name, args}` | a tool is running (not sent for a tool waiting for approval) |
| `tool_result` | `{id, name, ok, summary}` | one line for the student |
| `confirm` | `{id, action, summary}` | the agent stops; the stream ends with no `done` |
| `done` | `{trace_id, usage: {prompt_tokens, completion_tokens, cost_usd}}` | end of turn |
| `error` | `{message}` | end of turn |

To continue after `confirm`, POST again with the same `conversation_id` and
`confirm: {id, approved}` (leave `message` empty). `approved: false` runs no tool and the agent
answers. A confirmation can be answered once; a second answer gives an `error` event. A confirm
request does not count against the daily limit.

Other statuses: `429` `{error: "daily_limit_reached", limit, message}` with `Retry-After` (a normal
JSON response, not a stream); `404` unknown conversation; `403` the conversation belongs to another
student.

## Read endpoints
- `GET /api/conversations/{id}` -> `{id, student_id, created_at, messages: [...]}` (OpenAI-style
  messages: `user`, `assistant` with optional `tool_calls`, `tool`).
- `GET /api/students/{id}/conversations` -> `[{id, created_at, title}]`, newest first.
- `GET /api/traces?student_id=` -> `[{id, conversation_id, student_id, status, started_at, duration_ms}]`.
- `GET /api/traces/{id}` -> the list fields plus `model_calls: [{provider, messages, output_text,
  tool_calls, usage, ms}]`, `tool_calls: [{id, name, args, ok, result, ms}]`, `error`.
  Status is `ok`, `error`, `waiting_for_confirmation` or `aborted` (client left).
- `GET /api/health` -> `{ok, provider}`. CORS allows `http://localhost:5173`.

## Tools
All take `student_id`; the agent fills it from the request and hides it from the model.
| tool | other args | confirmation |
|---|---|---|
| `get_today_plan` | none | no |
| `get_progress` | none | no |
| `get_test_result` | `test_id` | no |
| `get_last_code_run` | none | no |
| `list_mentor_slots` | `day` (weekday, lower case) | no |
| `book_mentor_slot` | `slot_id` | **yes** |
| `explain_failed_test` | `test_id` | no |
The exact JSON schemas: `copilot.tools.contract_schemas()`.

## Mock platform (port 8010)
`GET /students/{id}/today`, `GET /students/{id}/progress`, `GET /tests/{test_id}?student_id=`,
`GET /code-runs/last?student_id=`, `GET /mentor-slots?student_id=&day=`,
`POST /mentor-slots/{slot_id}/book` body `{student_id}` (answers `already_booked` when repeated, 409
if taken). Students `s1` (Asha, Frontend, failed `react-basics` twice, one failing code run) and
`s2` (Ben, Java, passed `java-basics`, two Thursday slots). Unknown student or item: 404.

At port time each mock endpoint maps to a real studentservice endpoint, called with the student's
own token (so the platform enforces what the student may see). See `PORTING.md`.
