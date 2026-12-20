"""Coordinator support in plain code (D-18, D-34): the case view the agent reads, the check that turns its
proposals into allowed state changes, and the morning report counts. The agent decides nothing itself."""
import re
from collections import Counter
from datetime import datetime
from statistics import median

from datetime import timedelta, timezone

try:
    from . import rules, store
except ImportError:  # Lambda imports shared.* as top-level
    from shared import rules, store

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


IST = timezone(timedelta(hours=5, minutes=30))
STATE_WORDS = {"reported": "reported, intake running", "triaged": "waiting for a van", "claimed": "a van has taken it",
               "en_route": "van on the way", "picked_up": "person in the van", "rerouted": "shelter said no; the app suggests another shelter (not accepted by it)",
               "refused": "person declined to come", "recheck_scheduled": "declined; re-check scheduled",
               "denied_at_shelter": "shelter said no; no new shelter yet", "delivered": "delivered",
               "duplicate": "duplicate", "cancelled": "cancelled"}


def _ist(ts):
    return datetime.fromisoformat(ts).astimezone(IST).strftime("%H:%M")


def _priority_why(c):
    flags = set(c.get("flags") or [])
    if flags & rules.MEDICAL:
        return f"flag {', '.join(sorted(flags & rules.MEDICAL))} (medical rule: urgent, call 112)"
    if flags & rules.VULNERABLE:
        return f"flag {', '.join(sorted(flags & rules.VULNERABLE))} (vulnerable rule: high)"
    t = c.get("min_temp_c")
    if t is not None and t < rules.BITTER_COLD_C:
        return f"tonight's low {t:.1f}°C is below {rules.BITTER_COLD_C}°C"
    return "no medical or vulnerable flag" if c.get("priority") else "not rated yet"


def case_answer(question, matches, ref, now):
    """Answer a question about one case from its stored record only (open or closed). Read-only: proposes nothing."""
    if not matches:
        return f"No case starting #{ref} in open or closed records."
    if len(matches) > 1:
        return f"#{ref} matches {len(matches)} cases: " + ", ".join("#" + c["case_id"][:8] for c in matches) + ". Use more of the id."
    c, q = matches[0], question.lower()
    asked = {k for k, words in {"status": ("status", "state", "why", "where is", "now", "cancel", "closed", "deliver"),
                                "location": ("location", "where", "landmark", "place"),
                                "situation": ("situation", "condition", "who", "detail", "describe", "what happened")}.items()
             if any(w in q for w in words)} or {"status", "location", "situation"}
    ago = int((now - datetime.fromisoformat(c["updated_at"])).total_seconds() // 60)
    lines = [f"#{c['case_id'][:6]} · as of {now.astimezone(IST).strftime('%H:%M')} IST · last change {ago} min ago."]
    closed = c["state"] in store.CLOSED
    for word in ("cancelled", "delivered", "duplicate"):
        if word[:6] in q and c["state"] != word:
            lines.append(f"Not {word}: its recorded state is {c['state'].replace('_', ' ')}.")
    if "status" in asked:
        if closed:
            end = next((e for e in reversed(c.get("events", [])) if e.get("to") == c["state"]), None)
            when = f" at {_ist(end['at'])} IST by {end['actor']}" if end else ""
            why = f" ({end['reason']})" if end and end.get("reason") else ""
            lines.append(f"Status: closed: {c['state']}{when}{why}.")
        else:
            crew = f", with {c['crew_id']}" if c.get("crew_id") and c["state"] in store.VAN_HOLDS else ""
            lines.append(f"Status: {STATE_WORDS.get(c['state'], c['state'])}{crew}.")
        if c.get("priority"):
            lines.append(f"Priority: {c['priority']}, because {_priority_why(c)}.")
        if c.get("destination"):
            lines.append(f"Shelter: {store.shelter_label(c['destination'])}.")
        hold = c.get("hold") or {}
        if not closed and c.get("destination"):
            if hold.get("until", 0) > now.timestamp():
                lines.append(f"Space: app hold for {hold.get('count', 1)} until "
                             f"{datetime.fromtimestamp(hold['until'], IST).strftime('%H:%M')} IST (prototype hold, not a shelter acceptance).")
            else:
                lines.append("Space: no active app hold; the crew must confirm before arrival.")
        for d in c.get("denied_shelters") or []:
            lines.append(f"Said no: {store.shelter_label(d)}" + (f" ({d['reason']})" if d.get("reason") else "") + ".")
        if c.get("recheck_note"):
            lines.append(c["recheck_note"] + ".")
    if "location" in asked:
        place = c.get("landmark_match") or c.get("landmark")
        if place or c.get("lat") is not None:
            where = place or f"{c['lat']:.4f}, {c['lon']:.4f}"
            lines.append(f"Location: {where} (from {c.get('location_source') or 'unknown source'}).")
        else:
            lines.append("Location: not recorded.")
    if "situation" in asked:
        if c.get("intake_pending") or c["state"] == "reported":
            lines.append("Details: intake not finished; fields below may be incomplete.")
        if c.get("enrich_error"):
            lines.append(f"Intake problem: {c['enrich_error']}.")
        who = [f"{c['count']} {'person' if c['count'] == 1 else 'people'}" if c.get("count") else None,
               c.get("gender"), c.get("age_group")]
        who = ", ".join(w for w in who if w)
        lines.append(f"Who: {who or 'not recorded'}. Flags: {', '.join(c.get('flags') or []) or 'none recorded'}.")
        lines.append(f"Report: \"{(c.get('text') or '').strip()[:160]}\"" if c.get("text") else "Report text: none.")
        if c.get("transcript"):
            lines.append(f"Voice note: \"{c['transcript'][:160]}\"")
        for n in (c.get("notes") or [])[-2:]:
            lines.append(f"Reporter update: \"{str(n.get('text', ''))[:120]}\"")
    if c.get("duplicate_of"):
        lines.append("Possible duplicate of " + ", ".join("#" + d[:6] for d in c["duplicate_of"]) +
                     " (code flag: an earlier report within 150 m and 2 h; not merged unless the coordinator does).")
    return "\n".join(lines)


# Proposal buttons only for an explicit request. Naming an action ("has a van been assigned?") is not a request.
# Negation, hold-off, conditional or yes/no-question wording fails closed: no buttons, and the answer says how to
# ask plainly. Every button still needs the coordinator's Confirm and a matching server receipt.
_HOLD_OFF = re.compile(
    r"\b(not|no|don'?t|dont|never|stop|avoid|without|nobody|none|wait|hold off|yet|if|unless|maybe|perhaps|whether|"
    r"in case|mat|nahi|nahin|na|agar|shayad|ruko)\b|n't\b|मत|नहीं|नही|अगर|शायद|रुको", re.I)
_QUESTION_START = re.compile(r"^\s*((has|have|had|is|was|were|are|did|does|do|kya)\b|क्या)", re.I)
_ACT = r"(send|assign|dispatch|cancel|release|merge|mark)"
_REQUEST = [re.compile(p, re.I) for p in (
    rf"^\s*(please\s+)?{_ACT}\b",                              # "Send a van to #5c44db"
    r"^\s*(please\s+)?get\b[^.?!]*\b(a|another|one)\s+(van|crew)\b",  # "Get #5c44db a van"
    r"^\s*(we\s+)?need a van (for|to|at)\b",                    # "Need a van for #5c44db"
    rf"\b(can|could|would|should) (you|we|i)\s+{_ACT}\b",      # "Can you send vans to ..."
    r"\b(can|could|would) (you|we|i)\s+get\b[^.?!]*\b(a|another|one)\s+(van|crew)\b",
    r"\b(which|what) (van|crew)s? should\b",                    # "Which van should go to #5c44db?"
    r"\bneeds? attention\b",                                    # board triage: suggests vans for waiting cases
    r"^\s*(please\s+)?suggest\b",
    r"\b(van|gaadi|gadi)\b[^.?!]*\bbhej(o| ?do|iye|ein|en)\b",  # "#5c44db ke liye van bhejo"
    r"\bbhej(o| ?do|iye|ein|en)\b[^.?!]*\b(van|gaadi|gadi)\b",
    r"(वैन|गाड़ी|गाडी)[^.?!।]*(भेजो|भेज दो|भेजिए|भेजें|भेजिये)",          # "#5c44db के लिए वैन भेजो"
)]
_MENTION = re.compile(r"\b(send|sent|assign|dispatch|cancel|release|merge|mark|vans?|crew|get|bhej\w*|gaadi|gadi)\b|भेज|वैन|गाड़ी", re.I)


def wants_action(question):
    """True only when the question plainly asks for an action to confirm."""
    if _HOLD_OFF.search(question) or _QUESTION_START.search(question):
        return False
    return any(p.search(question) for p in _REQUEST)


def action_note(question, offered):
    """One line telling the coordinator why there are no buttons, so unsupported wording is never a silent dead end."""
    if offered or not _MENTION.search(question):
        return None
    if _HOLD_OFF.search(question):
        return "No action offered for negated or conditional wording. Nothing was sent or changed."
    if not wants_action(question):
        return ('No action offered for this wording. To get one to confirm, ask plainly, e.g. "Send a van to #id", '
                "or use Send a van on Cases.")
    return "No action available now: the case may not be waiting, may be unclear, or no van is free. Check Cases."
