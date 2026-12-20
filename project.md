# Raat Rescue Ops: project plan

Team FrostByte · WeMakeDevs **Winter Hacks** (AWS Builder Center, Bharat Builds Tour Event 03) · Dec 17 8:00 AM IST to Dec 20 midnight IST, 2026.
Progress: `tasklist.md`. Choices and reasons: `decisions.md`. Read both before working.

## 1. Pitch
Reporting shelters in Delhi had a median of **10,957 unused places across 23 nights** while people sleep on the street in the cold. The beds are there; what fails is the night rescue operation. Raat Rescue Ops is the **incident-management system for cold-night rescue**. Spotters, van crews, shelter caretakers and a coordinator share one live board. Every report is tracked until the person is confirmed inside a shelter, or re-checked later if they refused.

## 2. The person and the moment
- **11:40 pm, 5°C, outside AIIMS gate 2.** A passer-by sees an old man shivering under a flyover. Today they can file a complaint in the Rain Basera app and never learn what happened.
- **On a DUSIB rescue van**, a crew of three has a pile of complaints, no route, no idea which shelter of the right kind has room, and no way to tell a shelter they are coming.
- **The caretaker of a full shelter** turns people away with nowhere to send them.
- **The coordinator** cannot see which cases have waited 3 hours.

**Users:** spotter (citizen or NGO volunteer), van crew, shelter caretaker, coordinator (DUSIB control room or NGO lead). The homeless person never needs a phone.

## 3. Evidence (sources in `decisions.md` D-15 / D-16)
- **DUSIB occupancy data.** On 23 warm-up and development nights, 183–192 of 382 shelters reported each night. The median nightly sum of unused places was 10,957. Availability at a specific site still needs confirmation.
- **15 rescue teams** (vehicle, driver, two attendants) cover the city, 10 pm–4 am, under DUSIB's Winter Action Plan 2025-26 ([NewsDrum/PTI, 14 Nov 2025](https://www.newsdrum.in/national/as-mercury-dips-delhi-govt-rolls-out-winter-action-plan-to-shelter-homeless-10754978)).
- **More than 4,400 people rescued** between Nov 15 and Dec 31, 2024 (621 in November, 3,826 in December), per a PTI report dated 2 Jan 2025 ([ThePrint](https://theprint.in/india/delhi-govts-night-shelter-provides-nutritious-meals-to-homeless-this-winter/2428326), [NewsDrum](https://www.newsdrum.in/national/delhi-govts-night-shelter-provides-nutritious-meals-to-homeless-this-winter-8586189)). Winter 2024-25, inferred from the report date.
- **About 1,167 people refused to move**, citing theft, fights and lack of space ([DNA](https://www.dnaindia.com/delhi/report-why-homeless-prefer-to-sleep-on-roads-than-in-night-shelters-2575443), **Jan 2018**, likely winter 2017-18; an old figure, cite it with its year).
- **204 unidentified bodies** found on Delhi's streets, 1 Dec 2025 to 6 Jan 2026, most believed to be homeless; 324 in the same period a year earlier. From Delhi Police ZIPNET listings, reported by [The Patriot, 12 Jan 2026](https://thepatriot.in/?p=80553). Say "unidentified bodies", not "cold deaths": causes are not given.
- **Some shelters deny entry** to people without Aadhaar or a phone number ([ThePrint](https://theprint.in/india/civil-society-organisations-urge-dusib-to-ensure-shelter-for-homeless-without-id/2418977)).
- **What exists:** DUSIB's *Rain Basera* app (Play Store, 500+ downloads, updated 30 Nov 2026). It covers the nearest shelter, a photo complaint and complaint status. No dispatch, routing, live beds, caretaker handoff or follow-up. **We are the operations layer behind such reports.**

## 4. What it does
1. **Spotter reports.**
   - Photo, GPS, plus a Hindi voice note or text ("AIIMS gate 2, budhe baba, kaanp rahe hain").
   - The case is created immediately; enrichment runs in the background.
2. **Enrichment.**
   - Transcribe hi-IN turns voice into text.
   - An LLM agent extracts structured fields: count, gender, age group, flags (elderly, child, sick, injured, intoxicated), landmark.
   - Amazon Location geocodes the landmark when GPS is missing.
   - **Rules set the priority** from the flags plus tonight's forecast minimum temperature (Open-Meteo, real).
   - A medical flag puts "Call 112 / 102" at the top of the screen. We never replace emergency services.
3. **Duplicate check.** A new case within 150 m and 2 h of an open case with a matching count and gender becomes a merge suggestion. The coordinator confirms; nothing merges automatically.
4. **Van crew.**
   - Live queue by priority and distance.
   - **Claim** is a conditional write (S3 `If-Match`), so two crews can never hold the same case.
   - Night route over claimed cases on real roads (Location route matrix, nearest-neighbour plus 2-opt, seat capacity).
   - Hindi audio instructions (Polly, voice Kajal).
5. **Destination (rules only).**
   - Filter shelters by suitability: women, family, children, recovery or general, from DUSIB `purpose`.
   - Rank by spare beds from the latest DUSIB report (staleness shown) and by road time.
   - Always give a backup.
6. **Caretaker.**
   - Sees incoming cases with ETA, then confirms arrival, which closes the case.
   - Or "can't take" with a reason (full, no ID, …): the app suggests the next shelter (no space held until the crew holds it again), and the denial is logged.
7. **Refusal.** The crew logs a reason and marks a blanket as given. If tonight's minimum is below 10°C, EventBridge Scheduler creates a **re-check in 2 hours** and the case comes back to the queue.
8. **Coordinator.**
   - Live map and board.
   - An agent with tools over live data: list or filter cases, find cases waiting too long, summarise the night, **propose** reassignments.
   - The coordinator confirms every action.
9. **Morning report** (06:00, EventBridge cron).
   - Counts computed in code: rescued, refused by reason, still open, shelter denials.
   - The LLM writes the narrative.
   - Shown in the app. SES email not built (needs the team's OK and verified addresses, D-34).

**Safety rule:** the LLM extracts fields and writes text. Priority, destination, re-check timing and every state change are plain code. The agent proposes and humans confirm.

## 5. Architecture (AWS region ap-southeast-2 only)
| Part | Service |
|---|---|
| Web app (React + Vite), hosting | Amplify Hosting |
| Login and roles (spotter, crew, caretaker, coordinator groups) | Cognito user pool |
| API | API Gateway HTTP API + Python Lambdas |
| Live updates | AppSync (Events API or GraphQL subscriptions); fallback 5 s polling |
| Data | S3 (DynamoDB is blocked in our account, D-25): `cases/<id>.json` holds state plus its append-only event log; `shelters.json` |
| Photos and audio | S3 (private, presigned upload, 7-day lifecycle) |
| Enrichment | S3 event → Lambda → Transcribe hi-IN → Strands agent → Location geocode → rules |
| Timers | EventBridge Scheduler (one-time re-checks); EventBridge cron (daily DUSIB pull, morning report) |
| LLM | Strands Agents 1.69, OpenAIModel on the Bedrock **mantle** endpoint (`bedrock_mantle_config`) |
| Maps, geocoding, routes | Amazon Location (geo-maps, geo-places, geo-routes) |
| Voice out | Polly (voice Kajal, hi-IN) |
| Email | SES (sandbox: verified addresses only) |
| Infrastructure as code | AWS SAM |

**Access** was checked with list calls on Dec 17: all of the above respond. Creating resources gets verified at the first deploy.

**Account constraints:**
- Bedrock runtime (Claude, Nova, Titan) is blocked; mantle works.
- No SMS or calls to India.
- The $20 spend cap pauses the project, so pay-per-request only and no always-on resources.

**Case states:** `reported → triaged → claimed → en_route → picked_up → delivered (closed)`. Branches:
- `refused → recheck_scheduled → triaged`;
- `denied_at_shelter → rerouted`;
- `duplicate` (merged);
- `cancelled`.

Each transition is one conditional write that checks the expected prior state and appends an event recording who, when and why.

**Reused code:**
- `pipeline/scrape.py` (`parse_index`, `parse_detail`): the Shelters loader.
- `pipeline/geocheck.py` (`in_delhi`, swap fix, `geocode`): shelter coordinates.
- `backend/shared/rules.py` `metres()`: great-circle distance pre-filter.

## 6. Evaluation (real data only)
- **Intake extraction.**
  - About 40 real Hindi/Hinglish voice notes recorded by the team and families: real voices, staged scenarios, hand-labelled.
  - Split frozen on day 1: 15 DEV, 25 TEST.
  - Field accuracy (count, gender, age group, flags, landmark geocoded within 300 m) vs a keyword-rules baseline.
  - TEST is used once, on day 4.
- **Shelters:** live DUSIB data, with staleness and non-reporting shown honestly.
- **Routing:** real Location road times. We claim no optimisation numbers.
- **Demo:** every case is staged by the team and labelled as a demo, and never claimed as a real rescue. Staged photos only.

## 7. Judging checklist (self-audit before submitting)
1. **Idea and impact:** who, why this season. Pitch says it in one line.
2. **Built on AWS (mandatory):** the video shows the AWS services at work.
3. **Design and usability:** each role screen usable by a stranger without help.
4. **Execution:** the full loop works end to end. One loop that works beats many features.
5. **Video under 3 minutes**, on YouTube: what, who, where AWS fits.

Also: public repo (history after Dec 17), team code YT8QGW, Builder Center student verification for each member, $100 credits form if needed.

## 8. Video plan (3 minutes)
- **0:00–0:20:** the night: 10,000 empty beds vs people on the street (DUSIB's own numbers), and the 204 unidentified bodies (causes not given).
- **0:20–1:50:** one staged case live on three phones. Spotter voice note → enriched case on the coordinator map → crew claims it and gets the route → caretaker sees "2 incoming, 9 min" → confirms arrival → case closed.
- **1:50–2:20:** a refusal: blanket logged, then the re-check firing 2 hours later; a shelter "can't take", the app suggesting the next shelter, and the crew holding space there.
- **2:20–2:45:** the coordinator agent finds unattended cases and proposes a reassignment; the morning report.
- **2:45–3:00:** AWS architecture, honest limits, what is real and what is staged.

## 9. Repo layout
```
project.md decisions.md tasklist.md CLAUDE.md README.md
pipeline/   DUSIB scraper, geocheck, shelter loader, analyze_overflow (shelter data + evidence)
backend/    SAM template.yaml, functions/<name>/app.py, shared/ (rules, store, ops, roads, geo, extract, dusib)
web/        React + Vite (role views: spotter, crew, caretaker, coordinator)
eval/       voice-note scripts and labels, keyword baseline, frozen split, score_intake.py
tests/      unit tests
docs/       architecture, demo script, video script
data/       parsed DUSIB CSVs (raw HTML is gitignored: it has staff phone numbers)
```

## 10. Day plan
- **Day 1 (Dec 17):**
  - access check (done);
  - SAM skeleton; data store (S3, see D-25);
  - case create, claim and transition API with tests;
  - Shelters loader;
  - first voice notes recorded and eval split frozen;
  - React skeleton with role switch and map.
- **Day 2:** enrichment pipeline, duplicate check, destination rules, crew queue and route ordering, spotter and crew screens.
- **Day 3:** live updates, caretaker screen (confirm, re-route), refusal re-check, coordinator agent (propose-only), morning report, Polly audio, DEV score.
- **Day 4:** audits (requirements vs brief, code, safety, secrets and contact details), TEST score once, README, architecture diagram, video, make the repo public before Dec 20 8 AM, submit.

## 11. Risks
- **Live updates:** AppSync creation may fail on this account. Fall back to polling.
- **SES sandbox:** email only to verified addresses.
- **Transcribe on real Hindi voices:** measured on 25 held-out notes (D-49); landmark is the weak field, so the spotter picks the place from a list or sends GPS.
- **Overlap with Rain Basera reporting.** Pitch as the operations layer behind it.
- **Heavy subject.** Frame it respectfully; never show real homeless people.
- **Budget cap.** Delete test stacks; pay-per-request only.

## 12. How we got here
1. Raat Basera Live (bed forecasting) was dropped after our own data showed overflow is tiny and absorbed next door (D-09, D-15).
2. Fog and closure-order ideas were dropped as "wrappers" a chatbot could replace.
3. Raat Rescue Ops was chosen (D-16).
