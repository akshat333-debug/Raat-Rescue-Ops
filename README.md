# Raat Rescue Ops

Incident management for cold-night rescue in Delhi. Spotters, van crews, shelter caretakers and a coordinator share one live board. Every report is tracked until the person is confirmed inside a shelter, or re-checked later if they refused.

Built on AWS for WeMakeDevs Winter Hacks (Dec 17–20, 2026) by team FrostByte.

## For judges
- **Live app:** https://main.dfj1qn8mebo0c.amplifyapp.com (spotter screen is open to anyone; staff screens need a login)
- **The problem:** Delhi's own shelter data (our analysis of DUSIB's nightly reports, 382 shelters) shows about 10,000 empty beds a night, while 204 unidentified bodies were found on Delhi's streets between 1 Dec 2025 and 6 Jan 2026. The beds exist; the night rescue operation (15 vans for the city) is what fails. Sources: [`project.md`](project.md) §3.
- **What it does:** a spotter reports a person in the cold (photo, Hindi voice note, GPS or landmark). The system triages it, a van claims it and gets a suitable shelter with real road times, the caretaker confirms arrival or says "can't take" and the case is re-routed, a refusal on a night colder than 10°C schedules a re-check 2 hours later, and a coordinator assistant suggests actions that a human confirms. A morning report counts the night.
- **AWS:** Lambda, API Gateway, Cognito, S3, Bedrock (via Strands Agents), Transcribe, Polly, Amazon Location, EventBridge Scheduler and cron, SAM. Diagram: [`docs/architecture.md`](docs/architecture.md).
- **Safety:** the AI extracts fields and writes text. Priority, shelter choice, timers and every state change are plain code with an audit log. Medical cases show "Call 112 / 102"; we never replace emergency services.
- **Honesty:** every case in the demo is staged by the team. Shelter data, road times, forecasts and all AWS calls are real.
- **Try it:** [`docs/demo-script.md`](docs/demo-script.md).

## Docs
- Plan: [`project.md`](project.md)
- Decisions: [`decisions.md`](decisions.md)
- Progress: [`tasklist.md`](tasklist.md)

## Layout
- `pipeline/`: DUSIB public shelter-occupancy scraper and analysis (shelter data source and evidence).
- `backend/`: AWS SAM app (`template.yaml`), Python Lambdas in `functions/`, shared logic in `shared/`.
- `web/`: React + Vite app with the four role screens.
- `eval/`: intake extraction evaluation on real recorded voice notes (see `eval/README.md`).
- `tests/`: unit tests.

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
Test users: `van-7` (crew), `caretaker-1`, `coordinator-1`, `spotter-1`. Set a password yourself (10+ chars, a number and a lowercase letter):
```
aws cognito-idp admin-set-user-password --region ap-southeast-2 --user-pool-id <UserPoolId output> --username van-7 --password '<your password>' --permanent
```
`web/.env.local` needs `VITE_COGNITO_CLIENT_ID` (the `UserPoolClientId` output).

## Known limits (honest list)
- **Live updates:** screens refresh every 5 s (polling), not pushed (`web/src/App.jsx`). Fine for 15 vans; AppSync would replace it.
- **Open list:** one S3 read per open case (`backend/shared/store.py`). Fine for a few hundred cases a night; an index object would be next.
- **Caretakers:** a caretaker picks their shelter on the phone to filter the list, but the API lets any caretaker confirm any case.
- **Spotter reports are public** (no login, by design: anyone can report). The API is throttled (5 requests/s); there is no other abuse filter, and the coordinator cancels false reports.
- **Shelter beds** come from DUSIB's daily public report, so spare-bed counts can be a day old. The date is shown next to every count.
- **Morning report** is shown in the app only; email (SES) is not built.
- **Intake accuracy:** being measured on 40 scripted notes recorded in the team's own voices (`eval/`). Until that number is in, we claim only that the pipeline works end to end.

## Hosting (Amplify Hosting, manual deploy)
```bash
cd web && npm run build && (cd dist && zip -qr ../site.zip .)
aws amplify create-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main   # gives jobId + zipUploadUrl
curl -X PUT -H "Content-Type: application/zip" --upload-file site.zip "<zipUploadUrl>"
aws amplify start-deployment --region ap-southeast-2 --app-id <AmplifyAppId> --branch-name main --job-id <jobId>
```
