# Raat Rescue Ops

Incident management for cold-night rescue in Delhi. Spotters, van crews, shelter caretakers and a coordinator share one live board. Every report is tracked until the person is confirmed inside a shelter, or re-checked later if they refused.

Built on AWS for WeMakeDevs Winter Hacks (Dec 17–20, 2026) by team FrostByte.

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
cd backend && sam build && sam deploy --guided --region ap-southeast-2
.venv/bin/python pipeline/load_shelters.py <SheltersTableName>   # from the repo root
```
Web:
```bash
cd web && npm install
echo "VITE_API_URL=<ApiUrl from sam deploy>" > .env.local
npm run dev
```

All demo cases are staged by the team. No real homeless people's photos or data are used. Raw DUSIB HTML is not committed because it lists staff phone numbers.
