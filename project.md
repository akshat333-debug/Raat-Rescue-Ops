# Raat Basera Live: project plan

Team FrostByte · WeMakeDevs **Winter Hacks** (AWS Builder Center, Bharat Builds Tour Event 03) · Dec 17 8:00 AM IST to Dec 20 midnight IST, 2026.
Status and next steps live in `tasklist.md`. Choices and their reasons live in `decisions.md`. Read both first.

## 1. One-sentence pitch
Delhi has thousands of empty night-shelter beds while hospital-side shelters overflow. We tell the **shelter caretaker, rescue van crew or outreach worker** which nearby shelter probably has a free bed *tonight*, using DUSIB's own public occupancy data, even though that data arrives a day late and a third of shelters don't report.

## 2. The person and the moment
- **Moment:** 11 pm, about 6°C. A shelter near AIIMS is full. A volunteer, a DUSIB rescue van or a passer-by has a person who needs a bed now.
- **Main user:** the caretaker of a full shelter (turning someone away). Also: DUSIB rescue van crews (15 teams, 10 pm to 4 am) and NGO outreach workers or citizens.
- **Not the user:** the homeless person. They often have no phone (D-04).

## 3. Evidence the problem is real (all from DUSIB's public report, pulled Dec 17)
- Source: https://www.delhishelterboard.in/occupancy-report/ (382 shelters, 7-night table) plus one page per shelter with a 30-night history and coordinates.
- Night of 14 Dec 2026: **19 shelters over capacity** (up to 157%), **158 under half full (about 9,900 empty beds)**, **129 of 382 did not report**.
- Figures for last night appear only the next morning (at 07:26 on Dec 17, 377 of 382 had no figure for Dec 16).
- DUSIB capacity numbers are disputed (CPR study says some are outdated). We say so in the video.
- Existing government app *Rain Basera* (Play Store `com.dusib.renbaseranightshelter`, updated 30 Nov 2026) finds the nearest shelter with directions and lets citizens report a sleeper. Its description mentions **no occupancy or free-bed information**. We are the occupancy-aware layer. (Verified from the store listing text only, not by installing it.)

## 4. What we build
1. **Pipeline** (EventBridge + Lambda): each morning, pull DUSIB's new figures and store them in DynamoDB. Score last night's forecast against them.
2. **Forecaster:** estimate tonight's occupancy and free beds per shelter, with an honest range, handling the reporting delay and missing shelters.
3. **Recommender (deterministic rules, never the LLM):** filter by suitability (women, family, children, general), then rank by predicted free beds and **road travel time** (Amazon Location route matrix). Always return a backup.
4. **Voice and text intake:** Hindi voice note ("AIIMS gate 3 ke paas ek aurat aur do bachche") goes to Transcribe hi-IN, then an LLM extracts the place and group (Strands agent on the Bedrock mantle endpoint), then Location geocodes. Answer is shown and read out in Hindi (Polly Kajal).
5. **Track-record page:** the app shows its own forecast-vs-reality for past nights.

**Safety rule:** the LLM only extracts fields and phrases the reply. Suitability and ranking are plain code. (An LLM once told us it was safe to sleep with a coal angithi indoors; rules own decisions.)

## 5. Proof plan (no simulations)
- Real data only. Backtest on real DUSIB nights with the reporting delay respected: to predict night *t* we only use nights up to *t-1*, and only from shelters that reported.
- **Frozen split** in `data/split.json`: first 7 nights warm-up, middle = DEV (tune here), last 7 = TEST (touch once, for the final number).
- Baselines to beat: last reported value; 7-night mean. Metrics: error in beds; how often our top pick really had a free bed vs the nearest shelter.
- **Live forward test:** publish forecasts for nights of Dec 17, 18 and 19 *before* they happen; score against DUSIB's next-morning reports. Video shows 3 real nights.
- Stated limit: reports are caretaker-entered, capacities disputed.

## 6. AWS stack (all verified working on our account, region ap-southeast-2 only)
| Need | Service |
|---|---|
| Daily pull, scoring | EventBridge, Lambda |
| Storage | DynamoDB (S3 for raw snapshots) |
| Geocoding, route matrix | Amazon Location (geo-places, geo-routes) |
| Hindi voice in | Transcribe hi-IN (batch) |
| Hindi voice out | Polly, voice Kajal |
| Intake agent | Strands Agents 1.69 on Bedrock **mantle** endpoint (kimi-k2.5, glm-5 or gpt-oss-120b) |
| App and hosting | Amplify (or S3 + CloudFront), API Gateway |
Constraints: Bedrock runtime (Claude, Nova, Titan) is blocked on this account; mantle works. No SMS or calls to India. $20 spend cap pauses the project, so no always-on resources. Cost per demo run is cents.

## 7. Judging checklist (self-audit before submitting)
1. Idea and impact: who, why this season. Pitch states the person and the moment.
2. Built on AWS (mandatory): the video must show AWS in use.
3. Design and usability: a stranger can use it without help.
4. Execution: one feature that works beats five that almost do.
5. Demo video under 3 minutes, on YouTube, showing what, who, and where AWS fits.
Also: public repo (history after Dec 17), team code YT8QGW, Builder Center student verification for each member, $100 credits form if needed.

## 8. Video plan (3 min)
- 0:00 map of Delhi at night: overflowing near hospitals, empty elsewhere (real numbers).
- Caretaker at a full shelter speaks a Hindi voice note, gets an answer in seconds with route.
- Next morning: DUSIB's real report confirms or corrects our forecast (3 real nights).
- AWS architecture on screen. Honest limits.

## 9. Repo structure
```
project.md      this plan
decisions.md    every decision with date and reason
tasklist.md     done / doing / next, kept current at every commit
CLAUDE.md       rules for any Claude session working here
pipeline/       scraper, geocoding, backtest, forecasters
data/           parsed CSVs and split.json (raw HTML is gitignored: contains staff phone numbers)
tests/          unit tests for the pipeline
app/            Lambda handlers and web app (to come)
infra/          AWS setup notes or templates (to come)
```

## 10. Risks
- The forecast may not beat the baselines by much because the data is very stable (see `decisions.md` D-09). Fallback is reworded value, decided by the team.
- Data gaps: about a third of shelters miss reports.
- Public repo must not contain contact details or credentials.
- Budget: $20 cap.
