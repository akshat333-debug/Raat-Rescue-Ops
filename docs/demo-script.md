# Demo script (end to end, about 12 minutes; the video cuts it to 3)

Every case here is **staged by the team** and the app footer says so (D-19). Use team members' voices and staged photos only: an object or a team member in a blanket, never a real homeless person.

## Before you start
- Passwords set for `van-7`, `caretaker-1`, `coordinator-1` (`backend/demo-logins.sh`).
- Use the live app (README link) or `cd web && npm run dev`. Open **three browser windows** (use private windows so each keeps its own sign-in):
  1. **Spotter** (*Report* tab): no sign-in. On a phone if possible (camera and mic).
  2. **Crew** (*Van* tab): sign in as `van-7`.
  3. **Coordinator** (*Control room* tab): sign in as `coordinator-1`. Use a fourth window, `caretaker-1`, for the caretaker steps, or sign out and back in.
- Check the open list is empty, or close leftovers as coordinator (**Not real: close** / **Close case**).
- Optional: check tonight's forecast minimum. Below 10°C the refusal re-check runs for real (scene C); above it the refusal stays `refused`, and that is also correct.

## Scene A: report to delivered (main loop)
1. **Spotter**: point at the top strip: tonight's low from Open-Meteo and the empty beds in Delhi shelters from the latest DUSIB count (both real, fetched live). Tap the quick details (elderly, shivering, no blanket) or take a photo, record a Hindi voice note, e.g. "Nizamuddin station gate 1 ke paas ek budhi aurat hai, bukhaar hai, kaanp rahi hai". Type the landmark "Nizamuddin station" (or allow GPS inside Delhi). **Send report**.
   - With a typed landmark, expect "Which one? Tap it to send" with matches and their areas. Tap "Nizamuddin Station, Nizamuddin".
   - Expect: a live tracker with the same progress rail as the staff cards: "Van teams can see it now. Waiting for a van." Keep this phone open: it updates by itself as the van takes the case, picks the person up and the shelter confirms ("Safe inside <shelter> tonight"). It shows the status, times and shelter name with its DUSIB number, never the person's details.
2. **Coordinator**: the stats strip at the top (open, urgent, waiting for a van, in a van, longest wait) and a "New report" notice at the bottom. Within about 30 s the case shows as **triaged, urgent**, with elderly, female and sick, the **Call 112 / 102** banner, tonight's minimum temperature, and the transcript. It appears amber on the map, and its progress line shows **Reported**.
3. **Crew (`van-7`)**: the case is at the top of the queue. **Take this case**.
   - Expect: the case moves under **Your cases**, "Going to <Women or Families shelter>", "N min by road, X spare beds (count of <date>)", "Backup: …". Road minutes come from Amazon Location.
   - Press **Hear in Hindi**: Polly (Kajal) reads the instruction.
   - Press **Plan my route** (useful with 2+ claimed cases).
   - In **Check group size and shelter eligibility**, set People and Shelter type, then **Confirm & hold for 1 h**. Expect "N held in this app until HH:MM IST · not a shelter acceptance". Until then the ticket says "App suggestion · no space held".
4. **Crew**: **On the way**, then **Picked up**. The progress line moves with each tap.
5. **Caretaker** (*Shelter* tab): first, as `coordinator-1` on the *Shelter* tab, pick the shelter the case is going to and tap **Assign caretaker here** for `caretaker-1` (a caretaker can only act for their assigned shelter; the API refuses anything else). Signed in as `caretaker-1`, the screen shows only people heading there ("1 incoming, closest N min away"). Before confirming, tap **History** on the card: reported, triaged, claimed, en route, picked up, each with who and when. **Confirm arrival**.
   - Expect: the case leaves the open board.

## Scene B: shelter can't take, app suggests the next shelter
1. Spotter: new text report, e.g. "ISBT Kashmere Gate bus stand, ek aadmi nashe mein, thand mein pada hai".
2. Crew: **Take this case** (destination should be a recovery or General shelter), **On the way**, **Picked up**.
3. Caretaker: **Can't take**, reason **full**, **Save**.
   - Expect: "Shelter said no. The next shelter below is the app's pick; its ticket says whether space is held.", the declined DUSIB number and refusal reason, and a **suggested** next shelter with a different DUSIB number (even when the names match), marked "App suggestion · no space held · not accepted by the shelter" until the crew holds space. A hold is the app's own 1-hour reservation of the reported count, not the shelter accepting the person. Crew screen updates within 5 s.
4. Crew: **Confirm & hold for 1 h** at the suggested shelter. The ticket changes to "held in this app until HH:MM IST · not a shelter acceptance".
5. Caretaker of the new shelter: **Confirm arrival** (disabled until the crew holds space). The reporter tracker says "Safe inside".

## Scene C: refusal, then re-check
1. Spotter: new report. Crew: **Take this case**, then **Refused to come**: reason (e.g. "afraid of theft"), tick **Blanket given**, **Save**.
2. Expect, depending on tonight's forecast minimum:
   - **Below 10°C (or unknown):** the card says "Refused on a cold night: back in the queue 2 h after"; **History** shows "re-check at HH:MM IST". Two hours later EventBridge Scheduler runs the re-check Lambda and the case returns to the queue as `triaged`.
   - **10°C or above:** "Refused to come", blanket logged, and the card says why no re-check was set ("No re-check: tonight's low 11.4°C is not below 10°C"). Coordinator can **Close case**.
3. For the video, do not wait 2 hours: show the scheduled time on screen, then the case back in the queue on a run where it already fired. Say which is which.

## Scene D: duplicate and coordinator assistant
1. Spotter: two reports about the same staged person, 1 minute apart, same place.
   - Expect on the second: "Maybe the same people as #…". Coordinator presses **Same as #…**. Only the later report can be marked; the API refuses a pair that would close both.
2. Leave one case unclaimed. Coordinator, under **Ask the assistant**: "Which cases have waited too long and what should I do?"
   - Expect in about 20 s: a short plain answer and **proposals**, each with a reason. For a case waiting for a van it suggests a free van: **Send van-7**. Others: release, cancel or duplicate (**Confirm …**). Nothing changes until you click; the map then draws a dashed line from the case to its shelter.
   - Point out: the AI only proposes; code checks every proposal against the state machine.

## Scene E: morning report
1. Coordinator: **Make report now** (the 06:00 IST cron does the same every day).
   - Expect: count tiles computed in code (reported, in a shelter, still open, cancelled, duplicates, sick or injured, re-checks, median minutes to shelter), refusal and denial reasons, and a short narrative that only restates them.

## After the run
- Coordinator: close anything left open, or run `python3 backend/seed_demo.py <ApiUrl>` to leave labelled staged cases for judges.
- Note what you saw that differs from "Expect" in `tasklist.md`.

## What is real and what is staged (say this in the video)
- **Real:** DUSIB shelter list and nightly occupancy, Amazon Location road times, Open-Meteo forecast, Transcribe, the LLM, Polly, the Scheduler timer, every state change and its audit log.
- **Staged:** the people and reports. No real rescue is claimed.
