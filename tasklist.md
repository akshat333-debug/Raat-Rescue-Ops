# Task list (single source of truth for progress)

**Last updated:** Dec 17, 2026, ~08:45 IST by Akshat's Claude session.
**Current focus:** D-09 is open (forecast headroom looks small). Next: spot-check geocodes, parser tests, forecaster v1 on DEV.

## How to continue (read this first)
1. `git pull`, then read `project.md`, `decisions.md`, and this file.
2. Pick the first unchecked task under **Next**. No task assignment; just continue.
3. Do the work. Run `python3 -m unittest discover tests` before committing (once tests exist).
4. In the **same commit**: tick the task here, add anything new to **Next**, log any decision in `decisions.md`, update "Last updated".
5. Commit with a plain message. **Never add a Claude co-author line.** Push to `main`.
Setup: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`. AWS credentials come from your own AWS login (region ap-southeast-2). Never commit credentials or raw HTML.

## Done
- [x] Idea chosen after tool and data checks (D-01, D-02, D-04)
- [x] Real data verified: DUSIB occupancy report (382 shelters, 7-night table), per-shelter 30-night history (11,460 shelter-nights pulled)
- [x] `pipeline/scrape.py`: index and detail scraper (index tested on live page; detail parser checked on shelter 050)
- [x] `pipeline/backtest.py`: frozen split (`data/split.json`), two baselines, nearest-shelter routing check
- [x] `pipeline/geocheck.py`: Delhi bounding-box check, swap fix, Amazon Location geocoding fallback
- [x] Private GitHub repo created, first commit pushed, no co-author trailer
- [x] Rain Basera Play Store listing read: nearest shelter and complaints, no occupancy info mentioned
- [x] Project docs: `project.md`, `decisions.md`, this file, `CLAUDE.md`
- [x] Coordinate fix and DEV baselines re-run: MAE 1.43 beds (both baselines); numbers in `decisions.md` D-09 and D-10
- [x] Parser cross-check: 1,366 overlapping nights, history vs index agree exactly

## In progress
- [ ] Nothing in progress. Start at the first item under Next.

## Next (in order)
- [ ] Spot-check about 20 of the 199 Location-geocoded shelters against the shelter name on a map; fix bad ones by hand (record in a small overrides CSV)
- [ ] Unit tests for `scrape.py` parsers (save one small HTML fixture in `tests/fixtures/`, no phone numbers)
- [ ] Check distinct-site issue: some shelters share one location (tents at one site); decide whether the recommender treats a site as one unit
- [ ] Forecaster v1 beyond baselines (day-of-week, trend, cluster effects, unreported-shelter handling); score on DEV only; log result in D-09
- [ ] Decide D-09 (rebuild vs reword) with the team once DEV numbers exist
- [ ] Recommender: suitability filter (women/family/children/general by `purpose`/name), then rank by predicted free beds and Location route-matrix time; always return a backup
- [ ] Re-test Bedrock runtime on the account; pick the mantle model for intake (D-14)
- [ ] Voice intake: Transcribe hi-IN, then Strands agent extraction, then geocode
- [ ] Lambda + EventBridge: daily DUSIB pull and morning scoring; DynamoDB tables
- [ ] Publish forecasts for night of Dec 17 *before* it happens; score next morning (repeat Dec 18, 19)
- [ ] Web app (caretaker view: place + group in, shelter + backup + route out, Hindi audio); track-record page
- [ ] Final TEST-split number (touch once)
- [ ] Audits: requirements vs judging brief, code audit (dead code, hardcoded values), safety check (no LLM decisions), secrets and contact-details scan
- [ ] README for judges, architecture diagram, 3-minute video (shows AWS), YouTube upload
- [ ] Each member: Builder Center student verification; claim $100 credits form (team code YT8QGW)
- [ ] Flip repo to public before Dec 20 8 AM; submit
