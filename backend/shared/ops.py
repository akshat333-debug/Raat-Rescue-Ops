"""Coordinator support in plain code (D-18, D-34): the case view the agent reads, the check that turns its
proposals into allowed state changes, and the morning report counts. The agent decides nothing itself."""
import re
from collections import Counter
from datetime import datetime
from statistics import median

try:
    from . import store
except ImportError:  # Lambda imports shared.* as top-level
    from shared import store

ACTIONS = {"release": "triaged", "cancel": "cancelled", "duplicate": "duplicate"}  # proposal -> target state


def rows(cases, now):
    """Compact open-case rows for the agent."""
    out = []
    for c in cases:
        out.append({"case_id": c["case_id"], "state": c["state"], "priority": c.get("priority"),
                    "crew": c.get("crew_id"), "flags": c.get("flags", []), "count": c.get("count"),
                    "text": (c.get("text") or c.get("transcript") or "")[:120],
                    "destination": store.shelter_label(c.get("destination")),
                    "duplicate_of": c.get("duplicate_of", []),
                    "minutes_since_update": int((now - datetime.fromisoformat(c["updated_at"])).total_seconds() // 60)})
    return out


def valid_proposals(proposals, cases, vans=()):
    """Keep only proposals a coordinator could actually carry out now; each gets the API transition it maps to.
    "assign" (send a van login in `vans` to a waiting case) becomes a claim made by the coordinator."""
    by_id = {c["case_id"]: c for c in cases}
    # the model may write "#c23746" (as shown on screen) and "Van\u20117" (a non-breaking hyphen): accept both
    def ref(x):
        x = str(x or "").strip().lstrip("#").lower()
        if x in by_id:
            return x
        matches = [k for k in by_id if len(x) == 6 and k.startswith(x)]
        return matches[0] if len(matches) == 1 else None
    out = []
    for p in proposals:
        p = {**p, "case_id": ref(p.get("case_id")), "of": ref(p.get("of")),
             "crew": re.sub(r"[\u2010-\u2015\u2212]", "-", str(p.get("crew") or "")).strip().lower()}
        c = by_id.get(p["case_id"])
        if p.get("action") == "assign":
            if c and c["state"] in store.CLAIMABLE and p["crew"] in vans:
                out.append({"case_id": c["case_id"], "action": "assign", "crew_id": p["crew"],
                            "reason": str(p.get("reason") or "")[:200]})
            continue
        to = ACTIONS.get(p.get("action"))
        if not c or not to or c["state"] not in store.ALLOWED_FROM[to]:
            continue
        if p["action"] == "release" and c["state"] not in ("claimed", "en_route"):
            continue
        if to == "duplicate" and (p.get("of") not in by_id or p.get("of") == c["case_id"]):
            continue
        out.append({"case_id": c["case_id"], "action": p["action"], "to": to, "reason": str(p.get("reason") or "")[:200],
                    **({"of": p["of"]} if to == "duplicate" else {})})
    return out


RANK = {"urgent": 0, "high": 1, "normal": 2}


def board_answer(question, cases, vans, now):
    q = question.lower()
    waiting = [c for c in cases if c["state"] in store.CLAIMABLE]
    urgent = sum(c.get("priority") == "urgent" for c in cases)
    lines = [f"{len(cases)} open · {len(waiting)} waiting · {urgent} urgent."]
    ref = re.search(r"#([0-9a-f]{6,32})\b", q)
    if ref:
        selected = [c for c in cases if c["case_id"].startswith(ref[1])]
        if len(selected) != 1:
            return "Case unavailable or ambiguous on the open board. Closure status unknown."
    elif "duplicate" in q:
        ids = {c["case_id"] for c in cases}
        selected = [c for c in waiting if ids.intersection(c.get("duplicate_of", []))]
        lines.append(f"{len(selected)} possible duplicates with an open match.")
    elif "wait" in q:
        selected = sorted(waiting, key=lambda c: c["created_at"])
    else:
        selected = sorted(cases, key=lambda c: (RANK.get(c.get("priority"), 3), c["created_at"]))
    for c in selected[:6]:
        minutes = max(0, int((now - datetime.fromisoformat(c["created_at"])).total_seconds() // 60))
        state = c["state"].replace("_", " ")
        crew = f" with {c['crew_id']}" if c["state"] in store.VAN_HOLDS and c.get("crew_id") else ""
        lines.append(f"#{c['case_id'][:6]} · {c.get('priority') or 'unrated'} · {state}{crew} · reported {minutes} min ago.")
    if len(selected) > 6:
        lines.append(f"{len(selected)-6} more on Cases.")
    if re.search(r"van|send|assign|dispatch|crew", q):
        for van in sorted(vans):
            held = ["#" + c["case_id"][:6] for c in cases if c.get("crew_id") == van and c["state"] in store.VAN_HOLDS]
            lines.append(van + (" holding " + ", ".join(held) if held else " free") + ".")
        if not vans:
            lines.append("No crew logins available.")
    return "\n".join(lines)


def van_pairs(cases, vans):
    """Which free van to send to which waiting case: code decides, the assistant only words it (D-66).
    Free = holding no case in store.VAN_HOLDS; vans in natural order (van-9 before van-10); cases most urgent first,
    then longest waiting."""
    busy = {c.get("crew_id") for c in cases if c["state"] in store.VAN_HOLDS}
    free = sorted((v for v in vans if v not in busy), key=lambda v: (len(v), v))
    waiting = sorted((c for c in cases if c["state"] in store.CLAIMABLE),
                     key=lambda c: (RANK.get(c.get("priority"), 3), c["created_at"]))
    return [{"case_id": c["case_id"], "action": "assign", "crew_id": v,
             "reason": f"{c.get('priority') or 'unrated'} case waiting longest for a van; {v} has no active case"}
            for v, c in zip(free, waiting)]

def night_counts(cases, since):
    """Counts for the morning report over cases reported at or after `since` (ISO time). Every number is code."""
    night = [c for c in cases if c["created_at"] >= since]
    refusals, denials, to_delivery = Counter(), Counter(), []
    for c in night:
        for e in c.get("events", []):
            if e["to"] == "refused":
                refusals[e.get("reason") or "no reason given"] += 1
            if e["to"] == "denied_at_shelter":
                denials[e.get("reason") or "no reason given"] += 1
            if e["to"] == "delivered":
                dt = datetime.fromisoformat(e["at"]) - datetime.fromisoformat(c["created_at"])
                to_delivery.append(round(dt.total_seconds() / 60))
    states = Counter(c["state"] for c in night)
    return {
        "reported": len(night), "delivered": states["delivered"], "cancelled": states["cancelled"],
        "duplicates": states["duplicate"], "still_open": len(night) - sum(states[s] for s in store.CLOSED),
        "medical": sum(1 for c in night if c.get("call_112")),
        "refusals": dict(refusals), "shelter_denials": dict(denials),
        "rechecks_scheduled": sum(1 for c in night for e in c.get("events", []) if e["to"] == "recheck_scheduled"),
        "median_minutes_to_delivery": median(to_delivery) if to_delivery else None,
    }


HINDI_FLAGS = {"elderly": "बुज़ुर्ग", "child": "बच्चा", "sick": "बीमार", "injured": "घायल", "intoxicated": "नशे में"}


def crew_instruction(case):
    """Short Hindi instruction for the van crew, built from case fields (read aloud by Polly)."""
    parts = ["अगला केस।"]
    if case.get("count"):
        parts.append(f"{case['count']} {'व्यक्ति' if case['count'] == 1 else 'लोग'}।")
    flags = [HINDI_FLAGS[f] for f in case.get("flags", []) if f in HINDI_FLAGS]
    if flags:
        parts.append(", ".join(flags) + "।")
    where = case.get("landmark") or case.get("near") or case.get("text") or case.get("transcript")
    if where:
        parts.append(f"जगह: {where[:150]}।")
    for label, key in (("ले जाना है", "destination"), ("बैकअप", "backup")):
        s = case.get(key)
        if s:
            parts.append(f"{label}: {s['name']}, सड़क से {round(s['road_minutes'])} मिनट।")
    if case.get("call_112"):
        parts.append("मेडिकल केस है, पहले 112 पर कॉल करें।")
    return " ".join(parts)


def report_email(report, app_url):
    """Plain-text email of a morning report: the written summary, then the raw counts it was written from."""
    c = report["counts"]
    lines = [f"{k.replace('_', ' ')}: {v}" for k, v in c.items() if not isinstance(v, dict) and v is not None]
    lines += [f"refused ({r}): {n}" for r, n in c.get("refusals", {}).items()]
    lines += [f"shelter said no ({r}): {n}" for r, n in c.get("shelter_denials", {}).items()]
    body = "\n".join([report["narrative"], "", "Numbers:", *lines, "", f"Open the control room: {app_url}",
                      "Every case on the demo system is staged by the team."])
    return f"Raat Rescue Ops: morning report for the night of {report['night_of']}", body


def report_recipients(raw):
    out = []
    for a in raw if isinstance(raw, list) else []:
        a = a.strip() if isinstance(a, str) else ""
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", a) and a not in out:
            out.append(a)
    return out
