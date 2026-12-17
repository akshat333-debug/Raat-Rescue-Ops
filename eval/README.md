# Intake extraction eval (D-20)

Real Hindi/Hinglish voice notes recorded by the team and families, describing **staged** scenarios
(no real homeless people). Goal: about 40 notes.

1. Record a note (phone voice memo, 5–20 s), e.g. "AIIMS gate 2 ke paas ek budhe baba hain, kaanp rahe hain".
   Vary speakers, noise (street, indoors), and content (count, gender, children, sick, landmark only, no landmark).
2. Save audio as `eval/audio/<id>.m4a` (gitignored; commit audio only if every speaker agrees).
3. Add one row to `labels.csv` with what a careful human hears. Label **before** running any model on it.
4. When about 40 rows exist, run `python3 eval/freeze_split.py` once. It writes `split.json` (15 DEV / 25 TEST)
   and refuses to run again. Tune only on DEV; score TEST once on Day 4.
5. Score: `python3 eval/score_intake.py dev baseline` and `python3 eval/score_intake.py dev llm` (needs AWS login).
   Fields: count, gender, age group (exact), flags (exact set, plus precision and recall per flag), landmark
   (geocoded with the live API's rules, right if within 300 m of the labelled place). A failed extractor call
   counts as wrong. Input is the labelled transcript, so this scores extraction, not Transcribe.

`labels.csv` columns:
- `id`, `speaker` (initials), `setting` (street/indoor/vehicle)
- `transcript`: what was said
- `count`: number of people (blank if not said)
- `gender`: male/female/mixed/unknown
- `age_group`: child/adult/elderly/mixed/unknown
- `flags`: `;`-separated from elderly, child, sick, injured, intoxicated (blank if none)
- `landmark`: place text as said (blank if none)
- `landmark_lat`, `landmark_lon`: true location of that landmark (look it up on a map)
