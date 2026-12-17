# Raat Rescue Ops

Incident management for cold-night rescue in Delhi. Spotters, van crews, shelter caretakers and a coordinator share one live board. Every report is tracked until the person is confirmed inside a shelter, or re-checked later if they refused.

Built on AWS for WeMakeDevs Winter Hacks (Dec 17–20, 2026) by team FrostByte.

- Plan: [`project.md`](project.md)
- Decisions: [`decisions.md`](decisions.md)
- Progress: [`tasklist.md`](tasklist.md)

## Layout
- `pipeline/`: DUSIB public shelter-occupancy scraper and analysis (shelter data source and evidence).
- `backend/`: AWS SAM app, Python Lambdas (to come).
- `web/`: React + Vite app (to come).
- `eval/`: intake extraction evaluation on real recorded voice notes (to come).
- `tests/`: unit tests.

## Setup
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
python3 pipeline/scrape.py --details      # pull DUSIB shelter data (1 request/sec)
.venv/bin/python pipeline/geocheck.py      # fix and fill shelter coordinates (needs AWS login)
```
AWS region: `ap-southeast-2`.

All demo cases are staged by the team. No real homeless people's photos or data are used. Raw DUSIB HTML is not committed because it lists staff phone numbers.
