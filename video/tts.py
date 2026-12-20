"""Voiceover for the demo video: one WAV per narration line (so captions can follow each line), from
Sarvam's text-to-speech (bulbul:v3). Key: SARVAM_API_KEY, or the file ~/.sarvam_key. Never committed.
A line is made again only when its text changed. Usage: python3 video/tts.py [speaker]"""
import base64, json, os, pathlib, sys, urllib.request

HERE = pathlib.Path(__file__).parent
OUT = HERE / "out"
key = os.environ.get("SARVAM_API_KEY") or (pathlib.Path.home() / ".sarvam_key").read_text().strip()
speaker = sys.argv[1] if len(sys.argv) > 1 else "priya"
PACE = 1.22
OUT.mkdir(exist_ok=True)
for s in json.loads((HERE / "scenes.json").read_text()):
    for i, line in enumerate(s["lines"]):
        wav, txt = OUT / f"{s['id']}-{i}.wav", OUT / f"{s['id']}-{i}.txt"
        said = f"{speaker}|{PACE}|{line['say']}"
        if wav.exists() and txt.exists() and txt.read_text() == said:
            continue
        body = {"text": line["say"], "language_code": "en-IN", "model": "bulbul:v3", "speaker": speaker,
                "pace": PACE, "speech_sample_rate": 44100}
        req = urllib.request.Request("https://api.sarvam.ai/text-to-speech", json.dumps(body).encode(),
                                     {"api-subscription-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                wav.write_bytes(base64.b64decode(json.load(r)["audios"][0]))
        except urllib.error.HTTPError as e:
            sys.exit(f"{wav.name}: HTTP {e.code} {e.read()[:300]!r}")
        txt.write_text(said)
        print("made", wav.name)
