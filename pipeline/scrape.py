"""Pull DUSIB night-shelter occupancy (public report) into tidy CSVs.

Usage: python3 pipeline/scrape.py [--details]
  index only : the 7-day table for all shelters (one request)
  --details  : also each shelter's page (30-night history, coordinates, purpose), 1 req/sec

Raw HTML goes to data/raw/<date>/ (gitignored: it lists staff phone numbers).
Parsed CSVs never include contact details.
"""
import csv, html, os, re, sys, time, urllib.request
from datetime import date, datetime

BASE = "https://www.delhishelterboard.in/occupancy-report/"
UA = {"User-Agent": "Mozilla/5.0 (RaatBaseraLive hackathon research; 1 req/sec)"}
ROOT = os.path.join(os.path.dirname(__file__), "..", "data")


def fetch(url, path):
    if not os.path.exists(path):
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            open(path, "wb").write(r.read())
        time.sleep(1)
    return open(path, encoding="utf-8", errors="ignore").read()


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


def parse_detail(t, as_of):
    """-> (shelter dict, list of nightly rows) from one shelter page."""
    f = {text(k): text(v) for k, v in re.findall(r"<tr[^>]*>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", t, flags=re.S)}
    # the page's JS names are swapped: "lng" holds latitude, "lat" holds longitude
    lat = re.search(r"var lng\s*=\s*([\d.]+)", t)
    lon = re.search(r"var lat\s*=\s*([\d.]+)", t)
    shelter = {
        "code": f.get("NS Code", ""), "name": f.get("NS Name", ""), "status": f.get("Status", ""),
        "capacity": num(f.get("Capacity", "")), "type": f.get("Type", ""), "purpose": f.get("Purpose", ""),
        "cluster": f.get("Group", ""), "district": f.get("Revenue Dist Name", ""),
        "lat": float(lat.group(1)) if lat else None, "lon": float(lon.group(1)) if lon else None,
    }
    i = t.rfind("Last 30 days occupancy")
    block = t[i:]
    # an unreported shift has an empty title ("Night  "), so blank -> None
    pairs = re.findall(r'title="Day\s*(\d*)".*?title="Night\s*(\d*)"', block, flags=re.S)
    labels = re.findall(r'rotate\(270deg\);\s*font-size:70%">(\d\d/\d\d)<', block)
    assert len(labels) == len(pairs), (shelter["code"], len(labels), len(pairs))
    nights = []
    for (d, n), lab in zip(pairs, labels):
        dd, mm = map(int, lab.split("/"))
        y = as_of.year - (1 if mm > as_of.month else 0)
        nights.append({"code": shelter["code"], "date": date(y, mm, dd).isoformat(),
                       "day": num(d), "night": num(n)})
    return shelter, nights


def write(path, rows):
    if rows:
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def main():
    today = date.today()
    raw = os.path.join(ROOT, "raw", today.isoformat())
    os.makedirs(raw, exist_ok=True)
    idx = parse_index(fetch(BASE, os.path.join(raw, "index.html")))
    write(os.path.join(ROOT, f"index_{today.isoformat()}.csv"), idx)
    codes = sorted({r["code"] for r in idx}, key=int)
    print(f"index: {len(codes)} shelters, {len(idx)} rows")
    if "--details" not in sys.argv:
        return
    shelters, hist = [], []
    for k, c in enumerate(codes, 1):
        try:
            s, n = parse_detail(fetch(f"{BASE}ns-detail.php?nsid={c}", os.path.join(raw, f"ns_{c}.html")), today)
        except Exception as e:  # one bad page must not kill the run
            print("skip", c, e)
            continue
        shelters.append(s)
        hist += n
        if k % 50 == 0:
            print(k, "pages")
    write(os.path.join(ROOT, "shelters.csv"), shelters)
    write(os.path.join(ROOT, f"history_{today.isoformat()}.csv"), hist)
    print(f"details: {len(shelters)} shelters, {len(hist)} shelter-nights")


if __name__ == "__main__":
    main()
