# Raat Rescue Ops

### Every report of a person out in the cold, tracked until they are inside a shelter bed.

**WeMakeDevs Winter Hacks 2026 (AWS Builder Center, Bharat Builds Tour Event 03) · Team FrostByte**

[![CI](https://github.com/akshat333-debug/Raat-Rescue-Ops/actions/workflows/ci.yml/badge.svg)](https://github.com/akshat333-debug/Raat-Rescue-Ops/actions/workflows/ci.yml) [![live app](https://img.shields.io/badge/live-app-2ea44f)](https://main.dfj1qn8mebo0c.amplifyapp.com) [![demo video](https://img.shields.io/badge/demo-3_min_video-red)](https://youtu.be/h6I4Jv8F54s) ![Built on AWS](https://img.shields.io/badge/built%20on-AWS-orange) ![people count](https://img.shields.io/badge/intake_people_count-25%2F25-brightgreen) ![Tests](https://img.shields.io/badge/tests-144%20passing-brightgreen) ![License: MIT](https://img.shields.io/badge/license-MIT-blue)

![The public Report screen: tonight's lowest temperature, empty beds counted from DUSIB data, a "Call 112 first" banner and the report form](docs/img/report.png)

*The public Report screen, live. Tonight's low comes from the forecast, the empty-bed count from DUSIB's own nightly reports. No login needed to report.*

**▶ Demo video (2:21, narrated, staged demo): https://youtu.be/h6I4Jv8F54s**  
**🌙 Try it live, on any phone: https://main.dfj1qn8mebo0c.amplifyapp.com** (staff logins in [Try it in 2 minutes](#try-it-in-2-minutes))

A van picks up a woman near Nizamuddin station. The shelter says it is full. Where should the driver go next, and who checks that she arrived?

Raat Rescue Ops connects the reporter, control room, van and shelter on one case. When a shelter declines, the system searches again from that shelter and excludes places that already said no. The reporter can follow the outcome.

**This is a staged prototype. It does not dispatch a real van or connect to DUSIB operations. Use fictional details and sample media only.** [Read the submission summary](docs/submission.md).

---

## The numbers

| | | |
|:---:|:---:|:---:|
| **10,957**<br>median unused places across reporting shelters on 23 nights | **204**<br>unidentified bodies found on Delhi's streets, 1 Dec 2025 to 6 Jan 2026 | **24 / 74**<br>overflow observations where the nearest other reporting shelter had a different listed purpose |
| **25 / 25**<br>people counted right from real Hindi/Hinglish voice notes (keyword baseline: 15/25) | **24 / 25**<br>condition flags (elderly, sick, injured…) exactly right, held-out TEST set scored once (baseline: 15/25) | **144**<br>unit tests; every push to `main` is tested, then deployed |

Run `python3 pipeline/analyze_overflow.py` with the included snapshot. See the source and limits of the mortality figure in [`project.md`](project.md) §3. Intake scores: [`eval/results.txt`](eval/results.txt).

## For the judges

| Judging criterion | Where to see it |
|---|---|
| Idea and impact: a real problem, a real person | [The problem](#the-problem) · [Why it beats the usual approach](#why-it-beats-the-usual-approach) |
| Built on AWS | [How AWS is used](#how-aws-is-used) · [`docs/architecture.md`](docs/architecture.md) · [`backend/template.yaml`](backend/template.yaml) |
| Design and usability | [Live app](https://main.dfj1qn8mebo0c.amplifyapp.com) on a phone · Hindi voice in, Hindi voice out · [`docs/design.md`](docs/design.md) |
| Execution: it works | [Try it in 2 minutes](#try-it-in-2-minutes) with shared staff logins · [CI](https://github.com/akshat333-debug/Raat-Rescue-Ops/actions/workflows/ci.yml) · [measured intake](#ai-that-suggests-code-that-decides) |
| Demo video, ≤ 3 min | [youtu.be/h6I4Jv8F54s](https://youtu.be/h6I4Jv8F54s) |
| Every decision and why | [`decisions.md`](decisions.md) (D-1 to D-74) |

## The problem
- **Capacity varies by shelter.** From 17 November to 9 December 2026, 183–192 of the 382 shelters reported each night. We sum positive capacity minus occupancy across reporting sites. That measures unused places at the time of a count. It cannot guarantee admission.
- **Distance alone misses important differences.** Six sites accounted for 74 observations of occupancy above capacity. In 24, the nearest other reporting site by straight-line distance had a different listed purpose. These are repeated site observations, not individual rescue outcomes.
- **The human stakes.** The 204 unidentified bodies are a separate historical figure. The source did not establish cause of death. See [the evidence](project.md#3-evidence-sources-in-decisionsmd-d-15--d-16).
- **Reporting already exists; what comes after does not.** DUSIB's Rain Basera app and the 14461 helpline feed its 24x7 control room ([delhishelterboard.in](https://delhishelterboard.in/)). We found no public tool for what follows a report: which van takes it, which shelter is suitable and has a bed, what happens when that shelter says no, whether the person got inside, and when to go back to someone who refused. Raat Rescue Ops is that layer. It could complement those channels.

## What it does
| Screen | Who | What they do |
|---|---|---|
| **Report** | anyone, no login | Describe the person (text or a Hindi voice note), add a photo, a landmark or GPS, send, then watch the case move live until the person is inside a shelter. Offline drafts stay on the phone. Confirmed locations retry automatically while the page is open. Choose an unconfirmed landmark after reconnecting. |
| **Van** | rescue van crew | Take a case, get a suitable shelter and a backup ranked by free beds and real road times, hear the case read out in Hindi, mark progress or a refusal with its reason. |
| **Shelter** | shelter caretaker | See who is heading to their shelter, confirm arrival, or say "can't take" and the app looks for another suitable shelter and flags unsuccessful searches. |
| **Control room** | coordinator | Live stats, a map (urgent cases pulse, a dashed line from each van to its shelter) and the board; send a named van (each van's load shown); an assistant that suggests actions the coordinator confirms; the morning report; staff never sign themselves up (adding logins is turned off for the shared demo coordinator). |

### One case, end to end
```mermaid
flowchart LR
  A[Spotter reports<br/>text, Hindi voice, photo, GPS] --> B[AI reads the report<br/>code sets priority]
  B --> C[Van takes it<br/>or control room sends one]
  C --> D[Code picks shelter + backup<br/>free beds, road times]
  D --> E{Shelter}
  E -- confirms --> F[Delivered<br/>reporter sees 'safe']
  E -- can't take --> D
  C -- person refuses --> G{Below 10°C?}
  G -- yes --> H[Re-check in 2 h<br/>case returns to queue]
```

## How AWS is used
| Service | What it does here |
|---|---|
| **AWS Lambda** (Python 3.12) + **API Gateway** HTTP API | The case API, enrichment, re-checks, assistant and morning report |
| **Amazon Bedrock** via **Strands Agents** | Reads the free-text or transcribed report into fields; explicit case review proposals; morning report wording |
| **Amazon Transcribe** (hi-IN) | Hindi voice notes into text |
| **Amazon Polly** (Kajal, Hindi) | Reads each case out to the van crew |
| **Amazon Location Service** | Landmark search, road-time route matrix for shelter choice, map tiles |
| **Amazon Rekognition** | Finds faces in spotter photos so they are blurred before anyone sees them |
| **Amazon Cognito** | Staff logins in groups: crew, caretaker, coordinator |
| **AWS AppSync** (subscriptions) | Live updates: every case write pings open screens, which refetch at once (pings carry no case data; reporters listen on a hash of their case id) |
| **Amazon SES** | Emails the 06:00 morning report to the team (verified addresses, kept out of git) |
| **Amazon S3** | Cases with their full event history (conditional writes, no double claims), shelters, media |
| **EventBridge Scheduler** and cron | One-time re-check 2 h after a cold-night refusal; 06:00 morning report; daily DUSIB shelter refresh |
| **AWS SAM**, **Amplify Hosting**, GitHub Actions (OIDC) | Infrastructure as code; every push to `main` is tested, then deployed |

Service and case-state diagrams: [`docs/architecture.md`](docs/architecture.md).

## AI that suggests, code that decides
- The AI only extracts fields (count, gender, age group, flags, landmark) and writes text. Its output is validated.
- Priority, shelter choice, timers and every state change are plain code (`backend/shared/rules.py`, `store.py`), each change logged with who and when.
- The control-room assistant can only *propose*. Which free van goes to which waiting case is picked by code (most urgent, then longest waiting); code drops any proposal that is not a legal move, and a human taps Confirm.
- Medical cases show "Call 112 / 102". The app never replaces emergency services.

**Measured, not claimed.** Intake on a held-out TEST set of 25 real Hindi/Hinglish voice notes, scored once (Transcribe hi-IN + GLM-5 on Bedrock, against a keyword-rules baseline on the same transcripts):

| Field | Ours | Keyword baseline |
|---|---|---|
| People count | 25/25 | 15/25 |
| Gender | 24/25 | 17/25 |
| Age group | 25/25 | 16/25 |
| Flags exactly right | 24/25 | 15/25 |
| Landmark within 300 m | 14/23 | 2/23 |

The notes are the team and families reading 40 staged situation cards (not spontaneous speech); labels were written before any recording; 15 DEV notes were used to fix the prompt and pick the model. Details: [`eval/results.txt`](eval/results.txt), D-49.

## Why it beats the usual approach

| | Report-and-refer tools (UK StreetLink, US outreach apps) | Raat Rescue Ops |
|---|---|---|
| When someone acts | alert passed to an outreach team; follow-up within about 24 hours (San Mateo) | the same night: a van takes the case on a live board |
| Where the person goes | decided later by the outreach team | code ranks suitable shelters by reported space and road time, with a backup when available |
| Shelter is full | left to the outreach team | caretaker taps "can't take"; the app looks for another suitable shelter and flags unsuccessful searches |
| Person refuses help | left to the outreach team | refusal reason logged; below 10°C a re-check is scheduled 2 h later |
| The person who reported | can opt in to hear a general outcome, reported within 14 working days (StreetLink) | a live tracker until "safe tonight", and can send the van updates |

Sources: [StreetLink FAQ](https://streetlink.force.com/Streetlink_faq); StreetLink's app stopped working in 2023 ([Mayor of London](https://www.london.gov.uk/media-centre/mayors-press-release/mayor-calls-for-life-saving-streetlink-app-to-be-reinstated)); [San Mateo County outreach app](https://www.smcgov.org/isd/homeless-outreach-request-app). In Delhi, DUSIB's Rain Basera app and the 14461 helpline take reports; Raat Rescue Ops demonstrates a possible workflow after a report.

## Try it in 2 minutes
Use separate tabs for the reporter, coordinator and van so each keeps its own session. For a quick run, use the coordinator’s Shelter view to select the assigned destination.

1. Open the [live app](https://main.dfj1qn8mebo0c.amplifyapp.com). On **Report**, describe someone (Hindi or English), pick a Delhi landmark, send. A tracker opens.
2. Sign in on **Control room** as `coordinator-1` and send a van to your case. Watch the tracker change.
3. Sign in on **Van** as that van. Verify the party size and eligibility, then choose **Confirm & hold for 1 h** (a 1-hour hold inside this app on the reported count, not an acceptance by the shelter). Mark **On the way** and **Picked up**.
4. On **Shelter**, select the destination. Choose **Can't take** to try a refusal. On **Van**, confirm space at the new shelter. Switch to that site and **Confirm arrival**. Watch the original tracker update.

| Screen | Username | Password |
|---|---|---|
| Van | `van-7` | <!-- demo-password -->`Amazondemo1` |
| Van (more vans, to try sending one from the control room) | `van-8`, `van-9`, `van-10` | same |
| Shelter | `caretaker-1` | same |
| Control room (sees every screen) | `coordinator-1` | same |

These are shared demo accounts on the live system, so you may see other judges' test cases. **Every case is staged; no real person is shown.** Two staged cases are always waiting for a van: every 30 minutes the system tops them up if judges took or closed them. A caretaker can only act for the shelter the control room assigned them to: to try the Shelter screen on your own report, sign in as `coordinator-1`, open *Shelter*, pick the shelter the case is going to, and tap *Assign caretaker here* for `caretaker-1`. To keep the demo inside its $20 budget, paid AI and map calls have a daily cap (200 public reports and 400 photo or voice uploads in all, and 50 reports and 100 uploads from one network address; 1,000 place lookups, 150 assistant questions); past it the API answers "limit used up" until midnight IST. Full walk-through: [`docs/demo-script.md`](docs/demo-script.md).

**Honesty:** every case in the demo is staged by the team. Shelter data, road times, forecasts and all AWS calls are real.

## Run it yourself
```
backend/template.yaml   AWS SAM: API, Lambdas, Cognito, S3, schedules
backend/functions/      api (case API), enrich (AI intake, voice, faces),
                        recheck, coordinator (assistant, morning report), shelters
backend/shared/         rules.py (priority, shelter choice), store.py (case state machine)
web/                    React + Vite app: Report, Van, Shelter, Control room
pipeline/               DUSIB shelter-occupancy scraper and analysis
eval/                   intake evaluation on real recorded voice notes
tests/                  144 unit tests (unittest, moto for S3)
data/                   parsed DUSIB shelter CSVs (names, capacity, nightly counts)
video/                  scripted demo video: recorder, Sarvam TTS voice-over, ffmpeg build
docs/                   architecture, demo script, design
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover tests     # tests
python3 pipeline/scrape.py --details             # pull DUSIB shelter data (1 request/sec)
.venv/bin/python pipeline/geocheck.py            # fix and fill shelter coordinates (needs AWS login)
```
Backend (AWS region `ap-southeast-2`):
```bash
backend/deploy.sh <artifact-bucket>      # not plain `sam deploy`, see decisions.md D-25
.venv/bin/python pipeline/load_shelters.py <DataBucketName>
python3 backend/seed_demo.py <ApiUrl>    # labelled staged cases for the board
```
Web:
```bash
cd web && npm install
echo "VITE_API_URL=<ApiUrl from deploy.sh output>" >> .env.local
echo "VITE_COGNITO_CLIENT_ID=<UserPoolClientId output>" >> .env.local
echo "VITE_MAP_KEY=$(aws location describe-key --key-name raat-rescue-ops-map --region ap-southeast-2 --query Key --output text)" >> .env.local
npm run dev
```
For AppSync updates, set `VITE_LIVE_URL`, `VITE_LIVE_HOST` and `VITE_LIVE_KEY` from the `LiveRealtimeUrl`, `LiveHost` and `LiveKey` stack outputs. Without these the UI polls. Use `http://localhost:5173` for the configured local origin.

The shared coordinator can reassign the demo caretaker only. Staff creation is reserved for a separate administrator. Existing staff users: `van-7`, `van-8`, `van-9`, `van-10` (crew), `caretaker-1`, `coordinator-1`, `spotter-1`. `backend/demo-logins.sh` sets one shared password on all but `spotter-1` (typed hidden, never on the command line) and can fill it into the table above. After judging, run it again with a new password and answer `n` to publishing, which locks judges out.

**CI/CD.** [`.github/workflows/ci.yml`](.github/workflows/ci.yml): every push and pull request runs the unit tests and the web lint and build. A push to `main` that passes both deploys the stack (`backend/deploy.sh`) and the site (Amplify). GitHub reaches AWS through a role it assumes with OIDC ([`backend/iam/github-trust.json`](backend/iam/github-trust.json), [`github-deploy-policy.json`](backend/iam/github-deploy-policy.json)): no access keys are stored, only `main` of this repo can assume it, and it can touch only this stack, its artifact bucket, the Amplify app and the map key. See D-55.

<details><summary>Manual site deploy (Amplify Hosting)</summary>

```bash
cd web && npm run build && (cd dist && zip -qr ../site.zip .)
aws amplify create-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main   # gives jobId + zipUploadUrl
curl -X PUT -H "Content-Type: application/zip" --upload-file site.zip "<zipUploadUrl>"
aws amplify start-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main --job-id <jobId>
```
</details>

## Operations and limits

This stack and its Cognito users are for staged exercises only. Keep pilot identities and data in a separate stack. Retire shared access after judging. Real admission still depends on a caretaker.

- Each shelter has one conditional S3 record. A crew holds places for an hour. An arrival counts against that snapshot until a fresh count. A release, refusal, denial or cancellation frees the hold. The case and bed records are separate writes. An interrupted release may retain a hold until expiry.
- A five-minute EventBridge sweep retries lost intake once and repairs pending or overdue cold-night rechecks. Staff see incomplete intake and pending timers on case cards.
- Run `python3 backend/dashboard.py` with an authorized AWS CLI profile to install the [CloudWatch dashboard](https://ap-southeast-2.console.aws.amazon.com/cloudwatch/home?region=ap-southeast-2#dashboards/dashboard/RaatRescueOps). Its four Logs Insights panels cover reports, time to claim, shelter outcomes and recovery.
- [Staged operator exercise](docs/operator-exercise.md) for usability evaluation.

## Docs
- [`project.md`](project.md): problem, evidence, product, architecture, evaluation plan
- [`docs/architecture.md`](docs/architecture.md): service and case-state diagrams, who decides what
- [`docs/demo-script.md`](docs/demo-script.md) and [`docs/video-script.md`](docs/video-script.md)
- [`docs/design.md`](docs/design.md): design references and rules
- [`decisions.md`](decisions.md): every decision with its reason; [`tasklist.md`](tasklist.md): progress

## Data and privacy
All demo cases are staged by the team. No real homeless people's photos or data are used; faces in uploaded photos are blurred (Rekognition finds them), and photos are re-encoded on the phone so their hidden metadata is not uploaded (the photo's time and place are read first and sent as case fields). Raw DUSIB HTML is not committed because it lists staff phone numbers.

## Team

**Team FrostByte:** Akshat Agrawal (lead) · Ishita Solanki · Hemang Dubey

## License
Code: [MIT](LICENSE). Shelter data: DUSIB's public nightly occupancy reports ([delhishelterboard.in](https://delhishelterboard.in/)). Forecast: [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Map tiles and routing: Amazon Location Service. Demo video voice-over: [Sarvam AI](https://www.sarvam.ai/) Bulbul text-to-speech; every person in the video is fictional and every case staged.
