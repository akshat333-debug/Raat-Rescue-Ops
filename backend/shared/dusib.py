"""DUSIB public occupancy report parsing. Shared by pipeline/scrape.py and the Shelters loader Lambda."""
import html
import re
from datetime import datetime

BASE = "https://www.delhishelterboard.in/occupancy-report/"


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def num(s):
    return int(s) if s.isdigit() else None  # "NA" -> None


def parse_index(t):
    """-> list of dict rows: one per shelter per (date, shift) from the 7-day table."""
    dates = re.findall(r'<td colspan="2">(\d\d/\d\d/\d{4})</td>', t)[:7]
    rows = []
    section = None
    # walk sections (RCC BUILDING / PORTA CABIN / ...) and shelter rows in document order
    for m in re.finditer(r'<td colspan="18">([^<]+)</td>|onclick="return spop\(\d+\)">', t):
        if m.group(1):
            section = m.group(1).strip()
            continue
        seg = t[m.end():]
        name = text(seg[: seg.find("</a>")])
        code = re.search(r"nsid=(\d+)", seg).group(1)
        cm = re.search(r"</div>\s*</td><td>(\d+)</td>(.*?)</tr>", seg, flags=re.S)
        if not cm:
            continue
        cells = re.findall(r'<td>\s*<span([^>]*)>(\d+|NA)</span>\s*</td>', cm.group(2))[:14]
        for i, (attrs, v) in enumerate(cells):
            rep = re.search(r"On (\d\d/\d\d/\d{4})\s*At (\d\d:\d\d:\d\d)", attrs)
            rows.append({
                "code": code, "name": name, "section": section, "capacity": int(cm.group(1)),
                "date": datetime.strptime(dates[i // 2], "%d/%m/%Y").date().isoformat(),
                "shift": "day" if i % 2 == 0 else "night", "count": num(v),
                "reported_at": (datetime.strptime(" ".join(rep.groups()), "%d/%m/%Y %H:%M:%S").isoformat()
                                if rep else ""),
            })
    return rows


def latest_nights(rows):
    """index rows -> {code: latest night with a reported count}; shelters that never reported are left out."""
    out = {}
    for r in rows:
        if r["shift"] != "night" or r["count"] is None:
            continue
        code = int(r["code"])
        if code not in out or r["date"] > out[code]["night_date"]:
            out[code] = {"night_date": r["date"], "night_count": r["count"], "capacity": r["capacity"],
                         "spare_beds": r["capacity"] - r["count"], "reported_at": r["reported_at"]}
    return out
