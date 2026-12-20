# Video script (3:00 max, YouTube)

About 420 spoken words, at a calm pace. Record the screens first (`docs/demo-script.md`), then record the voice over them. Every case shown is staged; keep the "Demo build: all cases are staged by the team" line visible in the app at least once.

| Time | On screen | Say |
|---|---|---|
| 0:00–0:20 | Night shot of a Delhi street (your own footage, no faces), then a chart: empty beds vs people over capacity at full shelters (both from DUSIB's reports) | "Every winter night Delhi's shelters report about ten thousand empty beds. That's from DUSIB's own nightly reports, which we analysed. Yet between the first of December 2025 and the sixth of January 2026, police listings show 204 unidentified bodies found on Delhi's streets, most believed homeless." |
| 0:20–0:35 | Title card: Raat Rescue Ops | "The beds exist. What fails is the night operation that gets people into them: 15 vans for the whole city. Raat Rescue Ops is the control room for that night." |
| 0:35–1:00 | Spotter phone: speak a Hindi voice note, type a landmark, press Report | "A passer-by sees someone in the cold. No app install, no login: a photo, a Hindi voice note, and a landmark if GPS is off. The case is on the board at once." |
| 1:00–1:20 | Coordinator board: the case turns urgent, flags, "Call 112 / 102", map pin | "Amazon Transcribe turns the voice into text. A model on Amazon Bedrock pulls out who it is: an old woman, with fever. Plain rules, not the AI, set the priority from those flags and tonight's forecast low. Anything medical says call 112 first." |
| 1:20–1:45 | Crew phone: Take this case; destination with road minutes and spare beds; Hear in Hindi plays | "A van claims it. Only one van can hold a case. The rules pick a women's shelter with free beds, 7 minutes by road on Amazon Location, plus a backup. The crew hears it in Hindi, read by Amazon Polly." |
| 1:45–2:05 | Caretaker phone: "1 incoming"; Can't take: full; app suggests the next shelter; crew holds space there; Confirm arrival | "The shelter is full tonight. The caretaker says so with one tap. The app suggests the next shelter, and the crew holds space there. The arrival is confirmed and the case closes, with every step logged." |
| 2:05–2:25 | Crew: Refused to come, afraid of theft, blanket given; "re-check at 22:52 IST"; later the case back in the queue | "Some people refuse to move. The crew logs why and leaves a blanket. On a night below 10 degrees, EventBridge Scheduler brings the case back two hours later, so nobody is forgotten." |
| 2:25–2:45 | Coordinator assistant answers; a suggestion with a Confirm button; morning report | "The coordinator can ask an assistant what needs attention. It only suggests, and a human confirms. At 6 AM a report counts the night, with numbers computed in code." |
| 2:45–3:00 | Architecture diagram (`docs/architecture.md`) | "All of it is serverless on AWS: Lambda, API Gateway, Cognito, S3, Bedrock, Transcribe, Polly, Location and EventBridge. Shelter data, road times and forecasts are real. The people in this demo are staged. Raat Rescue Ops: no report left behind." |

## Before uploading
- Add the intake accuracy line only once it is measured, worded exactly as logged in `decisions.md` ("40 scripted notes in real team voices").
- Don't show real homeless people, real faces, or anyone's phone number.
- Check the length is under 3:00, then upload to YouTube (unlisted or public) and put the link in the README.
