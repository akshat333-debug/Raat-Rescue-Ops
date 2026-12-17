# Demo script (end to end, about 12 minutes; the video cuts it to 3)

Every case here is **staged by the team** and the app footer says so (D-19). Use team members' voices and staged photos only: an object or a team member in a blanket, never a real homeless person.

## Before you start
- Passwords set for `van-7`, `caretaker-1`, `coordinator-1` (README, "Staff logins").
- `cd web && npm run dev`. Open **three browser windows** (use private windows so each keeps its own sign-in):
  1. **Spotter**: no sign-in. On a phone if possible (camera and mic).
  2. **Crew**: sign in as `van-7`.
  3. **Coordinator**: sign in as `coordinator-1`. Use a fourth window, `caretaker-1`, for the caretaker steps, or sign out and back in.
- Check the open list is empty, or cancel leftovers as coordinator.
- Optional: check tonight's forecast minimum. Below 10°C the refusal re-check runs for real (scene C); above it the refusal stays `refused`, and that is also correct.

## Scene A: report to delivered (main loop)
1. **Spotter**: take a photo, record a Hindi voice note, e.g. "Nizamuddin station gate 1 ke paas ek budhi aurat hai, bukhaar hai, kaanp rahi hai". Type the landmark "Hazrat Nizamuddin railway station" (or allow GPS inside Delhi). Send.
   - Expect at once: "Reported. Case <id> is on the board." plus where a typed landmark was placed.
2. **Coordinator**: within about 30 s the case shows as **triaged, urgent**, with elderly, female and sick, the **Call 112 / 102** banner, tonight's minimum temperature, and the transcript. It appears in orange on the map.
3. **Crew (`van-7`)**: the case is at the top of the queue. **Claim**.
   - Expect: "Take to <Women or Families shelter> (N min, X spare on <date>) · backup: …". Road minutes come from Amazon Location.
   - Press **Hear in Hindi**: Polly (Kajal) reads the instruction.
   - Press **Plan my route** (useful with 2+ claimed cases).
4. **Crew**: **en route**, then **picked up**.
5. **Caretaker**: the case shows with destination and ETA. **Confirm arrival**.
   - Expect: the case leaves the open board. Coordinator opens history: reported → triaged → claimed → en_route → picked_up → delivered, each with who and when.

## Scene B: shelter can't take, automatic re-route
1. Spotter: new text report, e.g. "ISBT Kashmere Gate bus stand, ek aadmi nashe mein, thand mein pada hai".
2. Crew claims it (destination should be a recovery or General shelter), **en route**, **picked up**.
3. Caretaker: **Can't take**, reason **full**.
   - Expect: state `rerouted`, the denied shelter listed with its reason, a **new destination** (the old backup) and a new backup. Crew screen updates within 5 s.
4. Caretaker: **Confirm arrival** at the new shelter.

## Scene C: refusal, then re-check
1. Spotter: new report. Crew claims it, then **Refused to come**: reason (e.g. "afraid of theft"), tick **blanket given**.
2. Expect, depending on tonight's forecast minimum:
   - **Below 10°C (or unknown):** state `recheck_scheduled`, "re-check at HH:MM IST". Two hours later EventBridge Scheduler runs the re-check Lambda and the case returns to the queue as `triaged`.
   - **10°C or above:** stays `refused`, blanket logged. Coordinator can cancel it.
3. For the video, do not wait 2 hours: show the scheduled time on screen, then the case back in the queue on a run where it already fired. Say which is which.

## Scene D: duplicate and coordinator assistant
1. Spotter: two reports about the same staged person, 1 minute apart, same place.
   - Expect on the second: "Maybe the same as #…". Coordinator presses **Confirm duplicate of #…**. Only the later report can be marked; the API refuses a pair that would close both.
2. Leave one case unclaimed. Coordinator asks the assistant: "Which cases have waited too long and what should I do?"
   - Expect in about 20 s: an answer and **proposals** (release, cancel or duplicate), each with a reason and a **Confirm** button. Nothing changes until Confirm.
   - Point out: the AI only proposes; code checks every proposal against the state machine.

## Scene E: morning report
1. Coordinator: **Make report now** (the 06:00 IST cron does the same every day).
   - Expect: counts computed in code (cases reported, delivered, refusals by reason, shelter denials, re-checks, median minutes to delivery) and a short narrative that only restates them.

## After the run
- Coordinator: cancel anything left open.
- Note what you saw that differs from "Expect" in `tasklist.md`.

## What is real and what is staged (say this in the video)
- **Real:** DUSIB shelter list and nightly occupancy, Amazon Location road times, Open-Meteo forecast, Transcribe, the LLM, Polly, the Scheduler timer, every state change and its audit log.
- **Staged:** the people and reports. No real rescue is claimed.
