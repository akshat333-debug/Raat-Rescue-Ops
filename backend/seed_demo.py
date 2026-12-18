"""Put a few staged, clearly labelled demo cases on the live board so judges who sign in see work to do.

Goes through the public report route, so each case gets real triage, forecast and landmark lookup.
Every text starts with "DEMO staged" (D-19). Usage: python3 backend/seed_demo.py <ApiUrl>
"""
import json
import sys
import time
import urllib.request

CASES = [
    ("DEMO staged: ek budhi aurat, bukhar hai, kambal nahi hai", "Hazrat Nizamuddin Railway Station"),
    ("DEMO staged: do aadmi footpath pe so rahe hain, thand bahut hai", "Kashmere Gate ISBT"),
    ("DEMO staged: ek bachcha aur uski maa, bus stop ke neeche", "AIIMS, Ansari Nagar"),
    ("DEMO staged: ek aadmi nashe mein pada hai, haath pe chot hai", "Jama Masjid, Chandni Chowk"),
]


def main(api):
    for text, landmark in CASES:
        req = urllib.request.Request(api.rstrip("/") + "/cases", method="POST",
                                     data=json.dumps({"text": text, "landmark": landmark, "actor": "demo-seed"}).encode(),
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            c = json.load(r)
        print(c["case_id"][:6], c.get("landmark_match") or "(no landmark match)", "|", text)
        time.sleep(1.5)  # POST /cases is throttled to 1 request a second


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
