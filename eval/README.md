# Intake extraction eval (D-20)

Real Hindi/Hinglish voice notes recorded by the team and families, describing **staged** scenarios
(no real homeless people). Goal: about 40 notes.

1. Record the 40 scripts in [`RECORDING.md`](RECORDING.md) (phone voice memo, 5–20 s).
2. Save audio as `eval/audio/<id>.m4a` (gitignored; commit audio only if every speaker agrees).
3. `labels.csv` is already filled from the situation cards (written Dec 17, before any recording or model run).
   Fix a row only where your recording says something different. Never change a label after seeing a model's output.
4. When about 40 rows exist, run `python3 eval/freeze_split.py` once. It writes `split.json` (15 DEV / 25 TEST)
   and refuses to run again. Tune only on DEV; score TEST once on Day 4.
5. Score: `RRO_BUCKET=<DataBucketName> python3 eval/score_intake.py dev baseline` and `... dev llm` (needs AWS login).
   Fields: count, gender, age group (exact), flags (exact set, plus precision and recall per flag), landmark
   (geocoded with the live API's rules, right if within 300 m of the labelled place). A failed call counts as
   wrong. Input is the recording through Transcribe, so the number covers speech-to-text plus extraction.

## Results (Dec 18, 2026)

Full output in [`results.txt`](results.txt). TEST was scored once, after the prompt and model were frozen on DEV.

| TEST, 25 notes | keyword baseline | GLM-5 (live) |
|---|---|---|
| count | 15/25 | 25/25 |
| gender | 17/25 | 24/25 |
| age group | 16/25 | 25/25 |
| flags, exact set | 15/25 | 24/25 |
| landmark within 300 m | 2/23 | 14/23 |

Landmark is the weak field: for big sites (AIIMS, Jama Masjid) Amazon Location's point is often 400 to 800 m from the
OpenStreetMap point we labelled, and one ASR error ("अदपुर" for Azadpur) sends the place elsewhere. In the app the
spotter picks the place from a list or sends GPS (D-45), so voice landmarks are a fallback.

`labels.csv` columns:
- `id`, `speaker` (initials), `setting` (street/indoor/vehicle)
- `transcript`: optional; the scorer uses Amazon Transcribe on the recording, like the live app
- `count`: number of people (blank if not said)
- `gender`: male/female/mixed/unknown
- `age_group`: child/adult/elderly/unknown; for a group, the youngest present (any child makes it child)
- `flags`: `;`-separated from elderly, child, sick, injured, intoxicated (blank if none)
- `landmark`: place text as said (blank if none)
- `landmark_lat`, `landmark_lon`: true location of that landmark, taken from OpenStreetMap (not from Amazon Location,
  which the app itself uses, so the test is not circular). Blank when no place is named
