# Porting (the last step, with the lead)

## Shape
The copilot runs as a sidecar service beside the real backend (studentservice): its own process,
its own SQLite (or Postgres) for conversations, memory, traces and usage. It never touches the
platform database; it only calls the platform's HTTP API.

## What changes
1. **`platform_client.py`**: `PLATFORM_API_URL` points at the studentservice. Each method calls the
   matching real endpoint (the mock list in `CONTRACT.md` maps one to one; response shapes change,
   which is what the tool shaping absorbs). `_headers()` sends the student's own bearer token.
2. **Student id from the token, not the body**: validate the Keycloak JWT (issuer, signature,
   expiry) in a FastAPI dependency; take `student_id` from it and ignore the body field. Check
   conversation and trace ownership against it. Traces for mentors need a mentor role check.
   Today every read endpoint trusts the id in the URL; that is the mock-only shortcut.
3. **The token is forwarded per request**, so a tool call can only see what that student can see.
   No service account that reads everyone.
4. **The page**: `web/` is mounted in the real app shell (route, session, styling with the app's
   tokens). It calls the copilot through the same origin (reverse proxy `/copilot-api` -> sidecar)
   instead of CORS to localhost:5173; set the allowed origin by env.
5. **Config**: `GROQ_API_KEY` as a deployment secret, `COPILOT_DAILY_MESSAGES` and prices per env,
   `COPILOT_DB` on a persistent volume, backups with the rest.
6. **Go-live checks**: evals green on the real model; limits tested; a trace opens for a live
   conversation; the kill switch (one env flag hides the page for every role).
