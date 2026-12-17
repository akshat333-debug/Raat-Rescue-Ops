# Rules for Claude sessions in this repo

- First read `tasklist.md`, `decisions.md`, `project.md`. Continue from the first unchecked task; there is no task split between teammates.
- At every commit, update `tasklist.md` (tick, add, "Last updated") and log any decision in `decisions.md`.
- **Never add Claude as co-author** or any Claude attribution to commits or PR text.
- Ask the user before committing, pushing, or sending anything outside this machine.
- Hackathon discipline: verify domain claims against primary sources first; tune only on the DEV split, touch TEST once; if a fix could be "reword" or "rebuild", put that fork to the user (see `decisions.md` D-09).
- Real data only: no simulations or synthetic results in anything we claim.
- The LLM extracts and phrases; plain code decides (suitability, ranking, safety).
- Never commit raw HTML, credentials, staff names or phone numbers.
- AWS region is ap-southeast-2 only. No always-on resources (the $20 cap pauses the project).
- Replies and docs: plain and concise.
