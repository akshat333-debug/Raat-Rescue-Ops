"""Voiceover for the demo video: one WAV per scene from Sarvam's text-to-speech (bulbul).
Key: SARVAM_API_KEY, or the file ~/.sarvam_key. Never committed. Skips scenes already made;
delete video/out/<id>.wav to redo one. Usage: python3 video/tts.py [speaker]"""
import base64, json, os, pathlib, sys, urllib.request

HERE = pathlib.Path(__file__).parent
OUT = HERE / "out"
key = os.environ.get("SARVAM_API_KEY") or (pathlib.Path.home() / ".sarvam_key").read_text().strip()
speaker = sys.argv[1] if len(sys.argv) > 1 else "priya"
OUT.mkdir(exist_ok=True)
for s in json.loads((HERE / "scenes.json").read_text()):
    wav = OUT / f"{s['id']}.wav"
    if wav.exists():
        continue
    body = {"text": s["say"], "language_code": "en-IN", "model": "bulbul:v3", "speaker": speaker,
            "pace": 1.12, "speech_sample_rate": 44100}
    req = urllib.request.Request("https://api.sarvam.ai/text-to-speech", json.dumps(body).encode(),
                                 {"api-subscription-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            wav.write_bytes(base64.b64decode(json.load(r)["audios"][0]))
    except urllib.error.HTTPError as e:
        sys.exit(f"{s['id']}: HTTP {e.code} {e.read()[:300]!r}")
    print("made", wav.name)
