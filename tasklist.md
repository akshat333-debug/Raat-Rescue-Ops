# Task list (single source of truth for progress)

**Last updated:** Dec 17, 2026, ~11:30 IST by Akshat's Claude session.
**Project:** Raat Rescue Ops (D-16). Plan: `project.md`. Decisions: `decisions.md`.
**Current focus:** Day 1 build: SAM skeleton, DynamoDB tables, case API with tests.

## How to continue (read this first)
1. `git pull`, then read `project.md`, `decisions.md`, and this file.
2. Pick the first unchecked task under **Next**. No task assignment; just continue from where it stops.
3. Work test-first for backend logic. Run `python3 -m unittest discover tests` before committing.
4. In the **same commit**: tick the task here, add new tasks you discover, log any decision in `decisions.md`, update "Last updated".
5. Commit with a plain message. **Never add a Claude co-author line.** Push to `main`.

**Setup:** `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`. AWS credentials come from your own AWS login; region is always `ap-southeast-2`. Never commit credentials, raw HTML, real people's photos, or phone numbers.

## Done
- [x] Idea work and data checks (D-01 to D-15, now superseded where marked)
- [x] DUSIB pipeline: `pipeline/scrape.py` (382 shelters, 30-night history; parser cross-checked on 1,366 nights), `pipeline/geocheck.py` (swap fix; 199 shelters geocoded with Amazon Location)
- [x] Evidence analysis: `pipeline/analyze_overflow.py` (beds are not the bottleneck, D-15)
- [x] Switched to Raat Rescue Ops (D-16); stack chosen (D-17); safety, ethics and eval rules (D-18 to D-22)
- [x] AWS access check for every planned service (list calls OK; SES in sandbox)
- [x] Docs rewritten for Rescue Ops: `project.md`, `decisions.md`, this file, `CLAUDE.md`, `README.md`

## In progress
- [ ] Nothing in progress. Start at the first item under Next.

## Next: Day 1 (Dec 17)
- [ ] `backend/` SAM skeleton: `template.yaml` with HTTP API, one hello Lambda (Python 3.12), DynamoDB tables `Cases`, `Crews`, `Shelters`, `Events` (on-demand). Deploy once to confirm create permissions; record the result in D-17
- [ ] `backend/shared/models.py`: case states and allowed transitions (see `project.md` §5); unit tests for every allowed and disallowed transition
- [ ] Case API: create case, list open cases, claim (conditional write, no double claim), transition (conditional on prior state, appends to `Events`); tests including two crews claiming at once
- [ ] Shelters loader Lambda: reuse `pipeline/scrape.py` and `pipeline/geocheck.py` logic, write to `Shelters` table (no contact details); daily EventBridge cron
- [ ] Eval set: record about 10 voice notes today (team and family, staged scenarios, Hindi/Hinglish); write labels in `eval/labels.csv`; freeze the split in `eval/split.json` (15 DEV / 25 TEST when about 40 exist). Audio stays out of git unless every speaker agrees
- [ ] `web/` React + Vite skeleton: role switch (spotter, crew, caretaker, coordinator), map with Amazon Location tiles showing the shelters

## Next: Day 2 (Dec 18)
- [ ] Spotter screen: photo + GPS + voice/text; presigned S3 upload; case appears instantly
- [ ] Enrichment Lambda: Transcribe hi-IN → Strands agent extraction (pick model, D-14) → geocode landmark → rules priority (flags + Open-Meteo minimum temperature); medical flag shows "Call 112 / 102"
- [ ] Keyword-rules baseline extractor (for the eval comparison)
- [ ] Duplicate suggestion (150 m, 2 h, count + gender; D-22) with tests
- [ ] Destination rules: suitability by `purpose`, spare beds (with staleness), Location route time; always a backup; tests
- [ ] Crew screen: live queue, claim, night route (route matrix + nearest-neighbour + 2-opt, seat capacity); tests for the route ordering
- [ ] Cognito user pool with groups; login on the web app

## Next: Day 3 (Dec 19)
- [ ] Live updates: AppSync (fallback: 5 s polling)
- [ ] Caretaker screen: incoming with ETA; confirm arrival closes the case; "can't take" with reason → auto re-route to backup, denial logged
- [ ] Refusal flow: reason + blanket; EventBridge Scheduler re-check after 2 h when the minimum is below 10°C (D-21); case returns to the queue
- [ ] Coordinator screen: map + board; Strands agent with tools (list or filter cases, waiting too long, summarise, propose reassignment); human confirms each action
- [ ] Morning report Lambda (06:00 cron): counts in code, LLM narrative, shown in app, SES email to verified team addresses
- [ ] Polly Kajal audio for crew instructions
- [ ] Score the DEV split (`eval/score_intake.py`) vs the keyword baseline; log in `decisions.md`

## Next: Day 4 (Dec 20)
- [ ] End-to-end demo script in `docs/` run cleanly with 3 browsers (report → delivered; refusal → re-check; can't take → re-route; agent proposal; morning report)
- [ ] Audits: requirements vs judging brief (`project.md` §7); code audit (dead code, hardcoded values); safety (no LLM decisions); secrets and contact-details scan
- [ ] TEST split score (once); log it
- [ ] README for judges, architecture diagram (`docs/`)
- [ ] 3-minute video (shows AWS; staged cases labelled) → YouTube
- [ ] Delete test stacks / check spend
- [ ] Make the repo public before Dec 20 8 AM; submit

## Team admin
- [ ] Each member: AWS Builder Center student verification
- [ ] Claim the $100 credits form if needed (team code YT8QGW)
- [ ] Open decisions: D-13 (email NGO, needs approval), D-14 (model pick)
