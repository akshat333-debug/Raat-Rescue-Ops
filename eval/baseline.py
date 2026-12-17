"""Keyword-rules baseline for intake extraction: the thing the LLM has to beat (project.md section 6).
Written on Dec 17 before any voice note was labelled; do not edit it after looking at DEV or TEST results,
or the comparison stops being fair. Same output fields as backend/shared/extract.py Intake."""
import re

WORDS = {
    "elderly": ["budh", "buzurg", "boodh", "dada", "dadi", "amma", "baba", "बुज़ुर्ग", "बुजुर्ग", "बूढ़", "बुढ", "दादा", "दादी", "अम्मा", "बाबा", "old"],
    "child": ["bacch", "bachch", "bachi", "ladka", "ladki", "बच्च", "बच्ची", "लड़का", "लड़की", "child", "kid"],
    "injured": ["chot", "khoon", "behosh", "चोट", "खून", "बेहोश", "injur", "blood", "unconscious"],
    "sick": ["bimar", "beemar", "bukhar", "khaans", "khans", "बीमार", "बुखार", "खाँस", "खांस", "sick", "fever", "cough"],
    "intoxicated": ["nashe", "nasha", "sharab", "नशे", "नशा", "शराब", "drunk"],
}
FEMALE = ["aurat", "mahila", "ladki", "amma", "dadi", "auntie", "औरत", "महिला", "लड़की", "अम्मा", "दादी", "woman", "lady"]
MALE = ["aadmi", "admi", "baba", "dada", "ladka", "uncle", "आदमी", "बाबा", "दादा", "लड़का", "man "]
COUNTS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5}
LANDMARK = re.compile(r"(.{3,60}?)\s+(?:ke\s+paas|ke\s+bahar|par|pe|के\s+पास|के\s+बाहर|पर)\b", re.I)


def _has(text, words):
    return any(w.lower() in text for w in words)


def extract(text):
    t = f" {text.lower()} "
    flags = [f for f, words in WORDS.items() if _has(t, words)]
    female, male = _has(t, FEMALE), _has(t, MALE)
    gender = "mixed" if female and male else "female" if female else "male" if male else None
    count = next((n for w, n in COUNTS.items() if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", t)), None)
    if count is None and (m := re.search(r"\b(\d{1,2})\b", t)):
        count = int(m.group(1))
    age = "child" if "child" in flags else "elderly" if "elderly" in flags else ("adult" if gender else None)
    lm = LANDMARK.search(text)
    return {"count": count, "gender": gender, "age_group": age, "flags": sorted(flags),
            "landmark": lm.group(1).strip() if lm else None}


if __name__ == "__main__":
    import sys
    print(extract(" ".join(sys.argv[1:])))
