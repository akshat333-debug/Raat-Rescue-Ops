# Raat Rescue Ops

[![CI](https://github.com/akshat333-debug/Raat-Rescue-Ops/actions/workflows/ci.yml/badge.svg)](https://github.com/akshat333-debug/Raat-Rescue-Ops/actions/workflows/ci.yml) ![AWS](https://img.shields.io/badge/built%20on-AWS-orange) ![License: MIT](https://img.shields.io/badge/license-MIT-blue)

Delhi has about 10,000 empty shelter beds on a winter night, yet every winter unidentified bodies are found on its streets, most believed homeless. The beds exist; getting each person to one is what fails. Raat Rescue Ops tracks every report of someone out in the cold until that person is confirmed inside a shelter, or re-checked later if they said no.

**Live:** https://main.dfj1qn8mebo0c.amplifyapp.com  ·  Built on AWS for WeMakeDevs Winter Hacks (Dec 17–20, 2026) by team FrostByte.

| Screen | Who | What they do |
|---|---|---|
| Report | anyone, no login | Describe the person (text or Hindi voice), add a landmark or GPS, send, then watch the case move live until the person is inside a shelter |
| Van | rescue van crew | Take a case, get a suitable shelter and a backup on real road times, hear the case in Hindi, mark progress or a refusal |
| Shelter | shelter caretaker | See who is heading to their shelter, confirm arrival or say "can't take" (the case re-routes itself) |
| Control room | coordinator | Live stats, map (urgent cases pulse, dashed line to each van's shelter) and board, an assistant that suggests which van to send and other actions they confirm, the morning report |

## For judges
- **Live app:** https://main.dfj1qn8mebo0c.amplifyapp.com (spotter screen is open to anyone; staff screens need a login)
- **The problem:** Delhi's own shelter data (our analysis of DUSIB's nightly reports, 382 shelters) shows about 10,000 empty beds a night, while 204 unidentified bodies were found on Delhi's streets between 1 Dec 2025 and 6 Jan 2026. The beds exist; the night rescue operation (15 vans for the city) is what fails. Sources: [`project.md`](project.md) §3.
- **Why not just DUSIB's app or helpline?** Reporting already exists: DUSIB's Rain Basera app and the 14461 helpline feed its 24x7 control room ([delhishelterboard.in](https://delhishelterboard.in/)). We found no public tool for what comes after a report: which of the 15 vans takes it, which shelter is suitable and has a bed on real road times, what happens when that shelter says no, whether the person actually got inside, and when to go back to someone who refused. That is what this does. It would sit behind those channels, not replace them.
- **The 10,000 empty beds figure** is our sum of DUSIB's own published nightly occupancy reports (382 shelters), not a figure DUSIB states. Anyone can re-run it: `pipeline/scrape.py` then `pipeline/analyze_overflow.py`. Public capacity figures disagree (DUSIB's site says about 7,092 places in 197 permanent shelters; officials have also said 18,000), so we use only the nightly counts.
- **What it does:** a spotter reports a person in the cold (photo, Hindi voice note, GPS or landmark). The system triages it, a van claims it and gets a suitable shelter with real road times, the caretaker confirms arrival or says "can't take" and the case is re-routed, a refusal on a night colder than 10°C schedules a re-check 2 hours later, and the control room sends a named van (each van's current load shown) and an assistant suggests actions that a human confirms. A morning report counts the night. Reports made with no mobile signal are kept on the phone and send themselves once, when the signal returns; the site opens offline after one visit.
- **AWS:** Lambda, API Gateway, Cognito, S3, Bedrock (via Strands Agents), Transcribe, Polly, Amazon Location, Rekognition (blurs faces in spotter photos), EventBridge Scheduler and cron, SAM. Diagram: [`docs/architecture.md`](docs/architecture.md).
- **Compared with similar tools:** the UK's StreetLink passes a public alert to the local outreach team; the reporter can opt in to hear the general outcome, which teams report within 14 working days ([StreetLink FAQ](https://streetlink.force.com/Streetlink_faq)), and its app stopped working in 2023 ([Mayor of London](https://www.london.gov.uk/media-centre/mayors-press-release/mayor-calls-for-life-saving-streetlink-app-to-be-reinstated)). US tools such as Outreach Grid and San Mateo County's outreach app route GPS reports to outreach teams for follow-up within about 24 hours ([San Mateo County](https://www.smcgov.org/isd/homeless-outreach-request-app)). We run the same night: van, shelter bed on road times, the shelter's yes or no, and a live tracker for the reporter.
- **Safety:** the AI extracts fields and writes text. Priority, shelter choice, timers and every state change are plain code with an audit log. Medical cases show "Call 112 / 102"; we never replace emergency services.
- **Honesty:** every case in the demo is staged by the team. Shelter data, road times, forecasts and all AWS calls are real.
- **Try it:** open the live app. *Report* needs no login. For the staff screens, sign in on the *Van*, *Shelter* or *Control room* tab:

  | Screen | Username | Password |
  |---|---|---|
  | Van | `van-7` | <!-- demo-password -->`amazondemo1` |
  | Van (more vans, to try sending one from the control room) | `van-8`, `van-9`, `van-10` | same |
  | Shelter | `caretaker-1` | same |
  | Control room (sees every screen) | `coordinator-1` | same |

  These are shared demo accounts on the live system, so you may see other judges' test cases. Every case is staged. Two staged cases are always waiting for a van: every 30 minutes the system tops them up if judges took or closed them. A caretaker can only act for the shelter the control room assigned them to: to try the Shelter screen on your own report, sign in as `coordinator-1`, open *Shelter*, pick the shelter the case is going to, and tap *Assign caretaker here* for `caretaker-1`. To keep the demo inside its $20 budget, paid AI and map calls have a daily cap (200 public reports and 400 photo or voice uploads in all, and 50 reports and 100 uploads from one network address; 1,000 place lookups, 150 assistant questions); past it the API answers "limit used up" until midnight IST. A full walk-through is in [`docs/demo-script.md`](docs/demo-script.md).

## Docs
- [`project.md`](project.md): problem, evidence, product, architecture, evaluation plan
- [`docs/architecture.md`](docs/architecture.md): service and case-state diagrams, who decides what
- [`docs/demo-script.md`](docs/demo-script.md) and [`docs/video-script.md`](docs/video-script.md)
- [`docs/design.md`](docs/design.md): design references and rules
- [`decisions.md`](decisions.md): every decision with its reason; [`tasklist.md`](tasklist.md): progress

## Layout
- `pipeline/`: DUSIB public shelter-occupancy scraper and analysis (shelter data source and evidence).
- `backend/`: AWS SAM app (`template.yaml`), Python Lambdas in `functions/`, shared logic in `shared/`.
- `web/`: React + Vite app with the four role screens.
- `eval/`: intake extraction evaluation on real recorded voice notes (see `eval/README.md`).
- `tests/`: unit tests (110, standard library `unittest` with `moto` for S3).
- `docs/`: architecture, demo and video scripts.
- `data/`: parsed DUSIB shelter CSVs (names, capacity, nightly counts only).

## Setup
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
python3 pipeline/scrape.py --details      # pull DUSIB shelter data (1 request/sec)
.venv/bin/python pipeline/geocheck.py      # fix and fill shelter coordinates (needs AWS login)
```
Tests: `.venv/bin/python -m unittest discover tests`

Backend (AWS region `ap-southeast-2`):
```bash
backend/deploy.sh <artifact-bucket>      # not plain `sam deploy`, see decisions.md D-25
.venv/bin/python pipeline/load_shelters.py <DataBucketName>
```
Web:
```bash
cd web && npm install
echo "VITE_API_URL=<ApiUrl from deploy.sh output>" > .env.local
echo "VITE_MAP_KEY=$(aws location describe-key --key-name raat-rescue-ops-map --region ap-southeast-2 --query Key --output text)" >> .env.local
npm run dev
```

All demo cases are staged by the team. No real homeless people's photos or data are used. Raw DUSIB HTML is not committed because it lists staff phone numbers.

## Staff logins (Cognito)
To fill the board with labelled staged cases: `python3 backend/seed_demo.py <ApiUrl>`.

Test users: `van-7`, `van-8`, `van-9`, `van-10` (crew), `caretaker-1`, `coordinator-1`, `spotter-1`. `backend/demo-logins.sh` sets one shared password on all but `spotter-1` (typed hidden, never on the command line) and fills it into the table above. After judging, run it again with a new password and answer `n` to publishing, which locks judges out.
`web/.env.local` needs `VITE_COGNITO_CLIENT_ID` (the `UserPoolClientId` output).

## Known limits (honest list)
- **Live updates:** screens refresh every 5 s (polling), not pushed (`web/src/App.jsx`). Fine for 15 vans; AppSync would replace it.
- **Open list:** one S3 read per open case, in parallel (`backend/shared/store.py`); closed cases move to `closed/`, so the board reads only open ones (about 0.05-0.2 s inside the server). Fine for a few hundred open at once; an index object would be next.
- **Caretakers** are tied to one shelter by the control room; the API refuses a caretaker acting on a case going elsewhere. Assignments are kept in S3, not in Cognito.
- **Spotter reports are public** (no login, by design: anyone can report). They are throttled and capped per day (see *Try it*); there is no other abuse filter, and the coordinator cancels false reports.
- **Shelter beds** come from DUSIB's daily public report, so spare-bed counts can be a day old. The date is shown next to every count.
- **Typed landmarks are picked, not guessed.** One name can match many places (five "Hanuman Mandir" in five areas; "Jama Masjid" once geocoded to a mosque 10 km away). The spotter now chooses from up to 5 Delhi matches, each shown with its area. Loose text still lists loosely matching places, so the choice relies on the spotter reading the areas.
- **Paid AI routes are rate-limited** for the public demo logins: assistant 1 call per 5 s, morning report 1 per 10 s, new reports 1 per second, place lookups 2 per second.
- **Morning report** is shown in the app only; email (SES) is not built.
- **Intake accuracy (held-out TEST, 25 real voice notes, scored once):** Transcribe hi-IN + GLM-5 got count 25/25, gender 24/25, age group 25/25, flags exactly right 24/25, landmark within 300 m 14/23. Keyword-rules baseline on the same transcripts: 15/25, 17/25, 16/25, 15/25, 2/23. Notes are the team and families reading 40 staged situation cards (not spontaneous speech); labels were written before any recording. DEV (15 notes) was used to fix the prompt and pick the model. Details: [`eval/results.txt`](eval/results.txt), D-49.

## CI/CD (GitHub Actions)
[`.github/workflows/ci.yml`](.github/workflows/ci.yml): every push and pull request runs the unit tests and the web lint and build. A push to `main` that passes both then deploys the stack (`backend/deploy.sh`) and the site (Amplify). GitHub reaches AWS through a role it assumes with OIDC ([`backend/iam/github-trust.json`](backend/iam/github-trust.json), [`github-deploy-policy.json`](backend/iam/github-deploy-policy.json)): no access keys are stored, only `main` of this repo can assume it, and it can touch only this stack, its artifact bucket, the Amplify app and the map key. The role ARN and bucket are repo secrets. See D-55.

## Hosting (Amplify Hosting, manual deploy)
CI does this on every push to `main`; by hand:
```bash
cd web && npm run build && (cd dist && zip -qr ../site.zip .)
aws amplify create-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main   # gives jobId + zipUploadUrl
curl -X PUT -H "Content-Type: application/zip" --upload-file site.zip "<zipUploadUrl>"
aws amplify start-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main --job-id <jobId>
```

## Team FrostByte
Akshat Agrawal (lead), Ishita Solanki, Hemang Dubey.

## License
MIT, see [`LICENSE`](LICENSE). Shelter data comes from DUSIB's public nightly reports.
