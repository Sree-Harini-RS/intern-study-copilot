# Study copilot web

A small React chat page for the study copilot agent: streamed answers, visible tool calls, a confirmation card before actions, and a mentor traces page.

## Run

```
npm install
npm run dev        # http://localhost:5173, proxies /api to http://localhost:8000 (COPILOT_URL=http://localhost:8001 npm run dev if 8000 is busy)
```

The Python service must be running on port 8000. Other scripts: `npm run typecheck`, `npm run lint`, `npm test -- --maxWorkers=2`, `npm run build`.

## Pages

- `/` chat: pick a student (Asha or Ben), send messages, watch tool calls, approve or cancel actions. The usage line shows tokens and cost.
- `/traces` mentor view: traces for the chosen student; click one to see model calls, tool calls, and timings.

## Where things live

- `src/lib/protocol.ts`: request, event, and trace types (the contract with the service).
- `src/lib/sse.ts`: SSE frame parser. `src/lib/api.ts`: `streamChat` and the GET helpers.
- `src/pages/Chat.tsx`, `src/pages/Traces.tsx`, `src/app.css`.

## Add a UI for a new event

1. Add the event to the `ChatEvent` union in `src/lib/protocol.ts`.
2. Add a `case` in `handle()` in `src/pages/Chat.tsx` (TypeScript checks the shape of `e.data`).
3. Render the new state, and add a test with a mocked stream (see `src/pages/Chat.test.tsx` and `src/test-utils.ts`).

Growth points are marked `// TODO(intern): ...` (`grep -rn "TODO(intern)" src`).
