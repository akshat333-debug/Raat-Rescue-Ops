# Task list (single source of truth for progress)

**Last updated:** Dec 20, README and submission doc link to video v5 on YouTube.
**Project:** Raat Rescue Ops (D-16). Plan: `project.md`. Decisions: `decisions.md`.
**Left (Akshat):** submit before Dec 20 midnight IST. Repo is public, video is up.

**Current focus:** Day 3 built; demo script, architecture doc and judges README written (D-35). Team: set passwords and run `docs/demo-script.md`; record and label voice notes so DEV/TEST can be scored. Intake accuracy measured on held-out real voice notes (D-49).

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
- [x] Public-demo guards (D-48): daily spend caps, demo board top-up, caretakers bound to a shelter, mild-night refusal note, README differentiation
- [x] Switched to Raat Rescue Ops (D-16); stack chosen (D-17); safety, ethics and eval rules (D-18 to D-22)
- [x] AWS access check for every planned service (list calls OK; SES in sandbox)
- [x] Docs rewritten for Rescue Ops: `project.md`, `decisions.md`, this file, `CLAUDE.md`, `README.md`

- [x] Live staff loop re-run; assistant suggests vans; public live tracker for reporters; stats, notices, map motion (D-46)
- [x] UI polish: tonight strip, tap-to-add details, van sections, show on map; English words in the extractor (D-47)

## In progress
- [ ] Nothing in progress. Start at the first item under Next.

## Next: Day 1 (Dec 17)
- [x] Case store, test-first (`backend/shared/store.py`, `tests/test_case_store.py`, 6 tests): create, claim as one conditional transaction (second crew gets `Conflict`), state machine `ALLOWED_FROM` (illegal moves raise `InvalidTransition`, nothing logged), `Events` audit history, open-case list
- [x] API Lambda `backend/functions/api/app.py`: `POST /cases`, `GET /cases`, `GET /cases/{id}`, `POST /cases/{id}/claim`, `POST /cases/{id}/transition`; input validation, 400/404/409 errors. Smoke-tested locally against moto
- [x] SAM `backend/template.yaml`: HTTP API, `Cases`, `Events`, `Shelters` tables (on-demand), API and Shelters Lambdas (Python 3.12, arm64). `sam validate --lint` passes. `Crews` table deferred until crews have data of their own (D-24)
- [x] Shelters loader: `backend/shared/dusib.py` (index parser moved here, `pipeline/scrape.py` imports it), `backend/functions/shelters/app.py` (daily 12:30 IST, spare beds per shelter), `pipeline/load_shelters.py` (one-off static load). Checked on the real saved page: 279 shelters, 054 Delhi Gate at -16
- [x] Eval scaffolding: `eval/README.md` (how to record and label), `eval/labels.csv` (header only), `eval/freeze_split.py` (refuses to re-split)
- [x] `web/` React + Vite: role switch (spotter, crew, caretaker, coordinator), spotter report with GPS, crew claim / en route / picked up / refused, caretaker confirm arrival, coordinator cancel; 5 s polling. Builds and lints clean
- [x] First deploy (Dec 17): DynamoDB blocked by an org policy, so storage moved to S3 conditional writes (D-25). Live API checked: create, bad input 400, concurrent claims 200/409, illegal transition 409, walk to delivered with 4 events, missing case 404. Shelters loaded (382) and live DUSIB refresh updated 283 (first run parsed 0 once; guard kept data, rerun fine). Web app not yet pointed at the live API.
- [x] Web app on the live API (Dec 17): clicked through spotter report, crew claim / en route / picked up, caretaker confirm arrival, coordinator cancel; history shows all 4 events, no console errors. Browser location was stubbed in the test page because the preview pane blocks it.
- [x] Spotter without GPS: types a landmark; the API geocodes it with Amazon Location (Delhi only, match score at least 0.85, D-26) and tells the spotter where it placed the case. Checked live: Nizamuddin station and Hanuman Mandir placed; nonsense rejected with 400.
- [x] 40 situation cards (`eval/RECORDING.md`) with labels pre-filled in `eval/labels.csv`, landmarks from OpenStreetMap (D-37)
- [x] 40 notes recorded into `eval/audio/` (gitignored); split frozen Dec 18 (15 DEV / 25 TEST)
- [x] Map on coordinator and crew screens (`web/src/CaseMap.jsx`): MapLibre + Amazon Location tiles via API key `raat-rescue-ops-map` (D-27); shelters coloured by spare beds, open cases in orange, click for details. Checked in the browser.
- [x] Web app hosted on Amplify Hosting: https://main.dfj1qn8mebo0c.amplifyapp.com; API CORS, bucket CORS and map key locked to it plus localhost (D-40)
- [x] `GET /shelters`: all 382 shelters from `shelters.json` with latest spare beds (283 have a night count). Checked live.

## Next: Day 2 (Dec 18)
- [x] Spotter screen: photo + GPS + voice/text; presigned S3 POST (10 MB cap, 7-day expiry); case appears instantly. Upload path checked with curl; the browser mic/camera not yet tried on a phone
- [x] Enrichment Lambda (`backend/functions/enrich/app.py`, D-29): Transcribe hi-IN → Strands + gpt-oss-120b on mantle → rules priority (flags + Open-Meteo next-12-hour minimum) → duplicate suggestions; medical shows "Call 112 / 102". Checked live: text case triaged urgent in ~15 s; voice case transcribed and flagged as a possible duplicate in ~30 s
- [x] Keyword-rules baseline extractor (`eval/baseline.py`), frozen before any labels exist
- [x] Intake model picked on DEV: GLM-5 (D-14); coordinator agent stays on gpt-oss-120b
- [x] Duplicate suggestion (D-22, D-28): computed during enrichment; coordinator sees "Maybe the same as #…" and confirms with one button. Checked in the browser
- [x] Destination: `POST /cases/{id}/destination` (crew screen calls it on claim): 8 nearest suitable shelters, Location route matrix road minutes, `rules.pick_destination`, saved on the case with a backup. Checked live: family at Nizamuddin to a Families shelter 4.3 min away, intoxicated man at ISBT to General 3.2 min
- [x] Crew screen: queue sorted by priority, claim (auto destination + backup), "Plan my route" (`POST /crews/{crew}/route`, real road minutes, 6 seats). Checked in the browser
- [x] Cognito user pool with groups; login on the web app (D-30): pool, 4 groups, JWT authorizer, role checks with 6 tests, web sign-in with first-login password change. Board without a token gives 401

## Next: Day 3 (Dec 19)
- [x] Live updates: AppSync pings, 10 s polling as fallback (D-72)
- [x] Caretaker screen: incoming with ETA; confirm arrival closes the case; "can't take" with reason → auto re-route to backup, denial logged (D-32). Checked live
- [x] Refusal flow: reason + blanket; EventBridge Scheduler re-check after 2 h when the minimum is below 10°C (D-21); case returns to the queue (D-33). Checked live; cold path on a labelled test case
- [x] Coordinator screen: map + board; Strands agent with tools (list or filter cases, waiting too long, summarise, propose reassignment); human confirms each action (D-34). Agent checked live (18 s)
- [x] Morning report Lambda (06:00 IST cron + "Make report now"): counts in code, LLM narrative, shown in app (D-34)
- [x] SES email of the 06:00 morning report (D-73); [ ] team: send their emails, click the AWS verification mail
- [x] Polly Kajal audio for crew instructions (D-34): "Hear in Hindi" on the crew's own cases
- [x] Scorer `eval/score_intake.py` with 6 tests, written before any labels exist (D-36)
- [x] DEV scored vs keyword baseline; prompt fixes from DEV (D-49)

## Next: Day 4 (Dec 20)
- [x] Add shelter holds, crew verification, delayed intake and recheck recovery, CloudWatch dashboard, offline review, tracker times and control-room improvements (D-74)
- [x] Prepare staged operator exercise in docs/operator-exercise.md
- [x] Phone layout: 16px inputs (no zoom on focus), 44px buttons, spaced labels. Checked at 375 px on the spotter screen
- [x] Caretaker picks "My shelter" (kept on the phone): list shows only people heading there, with "N incoming". Not yet seen in a browser (needs a caretaker login); the API still lets any caretaker confirm any case
- [x] End-to-end demo script written: `docs/demo-script.md` (D-35)
- [ ] Run the demo script cleanly with 3 browsers (needs staff passwords) (report → delivered; refusal → re-check; can't take → re-route; agent proposal; morning report)
- [x] Secrets and contact-details scan; evidence fact-check (D-35, D-36)
- [x] Full live run of every flow via the deployed system; re-route timing fix; assistant state fix; safety audit (D-39)
- [x] Audit against the judging brief (Dec 20): all five met; gaps: one commit author, re-check firing not shown live
- [x] TEST scored once: GLM-5 count 25/25, flags 24/25, landmark 14/23 vs baseline 15, 15, 2 (D-49, `eval/results.txt`)
- [x] README for judges, architecture diagram (`docs/architecture.md`) (D-35)
- [x] Video script with timings and narration: `docs/video-script.md`; known limits listed in `README.md`
- [x] UI redesign (night theme, progress rail, chips, spotter confirmation), repo cleanup, MIT LICENSE, README rewrite (D-41)
- [x] Record the 3-minute video: `video/` scripts (D-69), 2:58, built locally in `video/out/` (not committed)
- [x] Video on YouTube: v5 https://youtu.be/h6I4Jv8F54s (Dec 20), linked in README and docs/submission.md; replaces v1
- [x] Video v5 (Dec 20, local only, not uploaded): 2:21, fresh staged case #f88165 on the live app, full hold, refusal, unheld suggestion, re-hold, arrival and Safe tonight; one Sarvam run. Output in git-ignored `video/out/v5/`. Upload is the team's call.
- [x] Video v2 notes (superseded by v5). v1 footage predates app holds, so these shots no longer match the app:
  - 04-van: ticket says "Going to …" with no hold. Re-record with **Confirm & hold for 1 h** and the "held in this app until … · not a shelter acceptance" line. Narration can add: "He holds space there for an hour; the shelter still decides."
  - 05-shelter: caption "Automatic re-route, no phone calls" and narration "moves to the backup shelter by itself" overstate it. Now: the app suggests the next shelter, no space held, and the crew holds space again before the desk can confirm arrival. Suggested line: "Her shelter is full. One tap says so. The app suggests the next shelter, and Suresh holds space there." Re-record: refusal, suggestion banner, re-hold, then Confirm arrival.
  - 06-tracker: fine ("Safe inside"); optionally show the in-between line "the crew has not held space there yet".
  - 08-assistant: still accurate. Optional: show "Get #id a van" giving one proposal to confirm.
  - 09-aws: list omits AppSync (live updates) and SES (morning email); add if time allows.
  - Problem facts (10,957 median unused places; 204 unidentified bodies, 1 Dec 2025 to 6 Jan 2026; 15 rescue teams) match README/D-35. Length 2:56, under 3:00.
- [x] Check spend ($0.00) and leftover resources (none) (D-42)
- [x] Secrets scan of full git history before the public flip: clean (D-42)
- [x] Judges get shared demo logins in the README (D-43)
- [x] Per-route limits on paid AI routes, polling paused in hidden tabs, staged demo cases seeded (D-44)
- [x] Spotter picks the landmark from Delhi matches with their area (D-45)
- [x] Team: run `backend/demo-logins.sh` (sets the password, fills the README, pushes)
- [x] Repo made public Dec 20 (history re-scanned first: clean)
- [ ] Submit on the hackathon page (live app, repo, video links) before Dec 20 midnight IST

## Team admin
- [x] Each member: AWS Builder Center student verification (all three confirmed Dec 19)
- [x] $100 credits form filled (team code YT8QGW)
- [x] No open decisions: D-14 decided (GLM-5), D-13 (NGO outreach) skipped
