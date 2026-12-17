# MentorFox study copilot (starter)

A chat assistant for MentorFox students. It looks things up using tools, asks before it does
anything that changes something, gives hints instead of answers, limits how much each student can
use it, and records what it did so a mentor can check. It runs with no API key and no real backend:
a fake model and a fake platform are included.

**New here? Read [docs/interns/copilot/README.md](docs/interns/copilot/README.md) first.**

## What you need

| Tool | Version | Used for |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | recent | the Python service (needs Python 3.12 or newer; uv can install it) |
| [Node.js](https://nodejs.org/) and npm | recent (checked with Node 24) | the web page in `web/` |

## Set up

From the repo folder:

```bash
uv sync
```

```bash
cp .env.example .env
```

`.env` holds your settings. The defaults work as they are. Never commit this file.

The service does **not** read `.env` by itself. You have to pass `--env-file .env` to `uv run`, as
in the commands below. If you leave it out, your settings are ignored and you get the defaults.

## Run it

You need three terminals.

Terminal 1, the fake platform (it stands in for the real MentorFox backend):

```bash
uv run uvicorn mock_platform.main:app --port 8010
```

Terminal 2, the copilot service:

```bash
uv run --env-file .env uvicorn copilot.main:app --port 8000
```

Terminal 3, the web page:

```bash
cd web && npm install && npm run dev
```

Open http://localhost:5173, pick a student (Asha or Ben) and ask `what should I do today`.
The Traces link at the top shows what happened behind each answer.

**If port 8000 is busy**, use 8001 for the copilot (`--port 8001`) and start the page with:

```bash
COPILOT_URL=http://localhost:8001 npm run dev
```

## Try it without the page

```bash
curl -N -X POST localhost:8000/api/chat -H 'content-type: application/json' \
  -d '{"student_id":"s1","message":"what should I do today"}'
```

You should see a stream of events: `start`, then `token`, `tool_call` and `tool_result` events,
and `done` at the end.

Booking takes two requests, because the student has to approve it:

1. Send `"book a mentor slot on thursday"` as student `s2`. The stream ends with a `confirm` event.
2. Send a second request with the same `conversation_id` (it is in the `start` event) and
   `"confirm":{"id":"<id from the confirm event>","approved":true}` instead of a message.

## Use a real model

The fake model only understands a few phrases. To use a real one, make your own key at
[console.groq.com](https://console.groq.com), then set these in `.env`:

```
LLM_PROVIDER=groq
GROQ_API_KEY=your-key
```

Restart the copilot service. http://localhost:8000/api/health should now say `"provider":"groq"`.

The Groq code has not been tested against the real Groq API yet. Expect to fix things.

## Check your work

Run these before you ask for a review. None of them needs the services to be running.

```bash
uv run ruff check .
```

```bash
uv run pytest -q
```

```bash
uv run python evals/run_evals.py
```

On the untouched starter you should see: ruff says `All checks passed!`, pytest shows 25 passed and
7 skipped, and the evals show `8/8 passed, 2 skipped`. The skipped ones are yours to do.

To run the evals with the real model:

```bash
uv run --env-file .env python evals/run_evals.py
```

If you changed anything in `web/`, also run these inside that folder:

```bash
npm run typecheck && npm run lint && npm test -- --maxWorkers=2 && npm run build
```

## Folders

| Folder | What is in it |
|---|---|
| `copilot/` | the service (Python, FastAPI). This is where most of your work is |
| `web/` | the chat page and traces page (React). See [web/README.md](web/README.md) |
| `mock_platform/` | the fake platform with two made-up students |
| `evals/` | example conversations that check the copilot behaves well |
| `tests/` | normal unit tests (pytest) |
| `docs/interns/copilot/` | the project docs |

The service saves its data in a file called `copilot.sqlite`. Delete it to start fresh.
