# Rules for Claude sessions in this repo

Project: **Raat Rescue Ops** (see `project.md`).

## Before and after work
- First read `tasklist.md`, `decisions.md`, `project.md`. Continue from the first unchecked task; there is no task split between teammates.
- At every commit, update `tasklist.md` (tick, add, "Last updated") and log any decision in `decisions.md`.
- **Never add Claude as co-author** or any Claude attribution to commits or PR text.
- Ask the user before committing, pushing, deploying, or sending anything outside this machine.

## Product rules
- **Rules decide; the LLM only extracts and writes text.** Priority, destination, re-check timing and state changes are plain code. The coordinator agent only *proposes*; a human confirms (D-18).
- Every case state change is one conditional write (S3 `If-Match` on the case object) that checks the expected prior state and appends to the case's event log (D-25).
- **Demo cases are staged by the team and labelled.** Staged photos only. Never real homeless people's faces or data; never claim a real rescue (D-19).
- Medical flags show "Call 112 / 102". The app never replaces emergency services.

## Hackathon discipline
- Verify domain claims against primary sources first.
- Tune on DEV only; touch TEST once.
- If a fix could be "reword" or "rebuild", put the fork to the user.
- Real data only: no simulations or synthetic results in anything we claim. No Polly-generated audio in the eval.

## Code conventions
- Backend: Python 3.12 Lambdas under `backend/functions/<name>/app.py`; shared logic in `backend/shared/`; unit tests in `tests/` (`python3 -m unittest discover tests`). Write logic test-first.
- Frontend: React + Vite in `web/`.
- AWS: region `ap-southeast-2` only. Pay-per-request resources only ($20 cap pauses the project). Infrastructure in SAM `backend/template.yaml`.
- Bedrock: runtime is blocked; use the **mantle** endpoint via Strands `OpenAIModel` (`bedrock_mantle_config`).
- Never commit raw HTML, credentials, staff names, phone numbers, or real people's photos.
- Replies and docs: plain and concise.
