"""Plain-code rules. The LLM only extracts fields; every decision here is deterministic (D-18)."""
import math
from datetime import date, datetime, timedelta

MEDICAL = {"sick", "injured"}
VULNERABLE = {"elderly", "child", "intoxicated"}
BITTER_COLD_C = 5  # D-28: below this forecast minimum, every case is at least high


def priority(flags, min_temp_c):
    """(level, show_112) from extracted flags and tonight's forecast minimum (deg C, or None if unknown)."""
    flags = set(flags)
    if flags & MEDICAL:
        return "urgent", True
    if flags & VULNERABLE or (min_temp_c is not None and min_temp_c < BITTER_COLD_C):
        return "high", False
    return "normal", False


CLOSED = ("delivered", "duplicate", "cancelled")  # same as store.CLOSED
DUP_METRES = 150  # D-22
DUP_SECONDS = 2 * 3600  # D-22


def metres(a_lat, a_lon, b_lat, b_lon):
    """Great-circle distance in metres."""
    la1, lo1, la2, lo2 = map(math.radians, (a_lat, a_lon, b_lat, b_lon))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6_371_000 * 2 * math.asin(math.sqrt(h))


def _compatible(a, b):
    # unknown (not yet extracted) matches anything: this only suggests, the coordinator decides
    return a is None or b is None or a == b


def duplicate_suggestions(new, open_cases):
    """case_ids of earlier open cases that may be the same people as `new`, nearest first (D-22). Never merges."""
    t = datetime.fromisoformat(new["created_at"])
    hits = []
    for c in open_cases:
        if c["case_id"] == new["case_id"] or c["state"] in CLOSED:
            continue
        d = metres(new["lat"], new["lon"], c["lat"], c["lon"])
        dt = (t - datetime.fromisoformat(c["created_at"])).total_seconds()
        # earlier reports only (ties by id), so two reports never point at each other
        earlier = dt > 0 or (dt == 0 and c["case_id"] < new["case_id"])
        if d <= DUP_METRES and earlier and dt <= DUP_SECONDS and _compatible(new.get("count"), c.get("count")) \
                and _compatible(new.get("gender"), c.get("gender")):
            hits.append((d, c["case_id"]))
    return [cid for _, cid in sorted(hits)]


STALE_DAYS = 2  # D-28: a night count older than this is treated as unknown


def suitable_purposes(person):
    """DUSIB `purpose` values that may take this person/group, in preference tiers (D-28)."""
    count = person.get("count") or 1
    gender, age = person.get("gender"), person.get("age_group")
    has_child = age == "child" or "child" in (person.get("flags") or [])
    if has_child and count == 1 and gender != "mixed":
        return [["Children"]]
    if gender == "mixed" or (has_child and count > 1):
        return [["Families"]]
    if gender == "female":
        return [["Women", "Families"]]
    if "intoxicated" in (person.get("flags") or []):
        return [["Drug addicts", "Recovery Shelter"], ["General"]]
    return [["General"]]


def fresh_beds(shelter, day):
    night = shelter.get("night_date")
    if night and 0 <= (day - date.fromisoformat(night)).days <= STALE_DAYS:
        return shelter.get("spare_beds")
    return None


def pick_destination(person, shelters, road_minutes, today):
    """(primary shelter_id, backup shelter_id or None). Ranks suitable shelters that have a road time by:
    fresh count with enough beds, then unknown/stale count. Excludes known shortages. Break ties by preference tier,
    then road minutes; then more spare beds. Plain code only (D-18)."""
    count = person.get("count") or 1
    tiers = [[person["crew_purpose"]]] if person.get("crew_purpose") else suitable_purposes(person)
    day = date.fromisoformat(today)
    ranked = []
    for s in shelters:
        sid = s["shelter_id"]
        tier = next((i for i, t in enumerate(tiers) if s.get("purpose") in t), None)
        if tier is None or sid not in road_minutes:
            continue
        spare = fresh_beds(s, day)
        if spare is not None and spare < count:
            continue
        ranked.append((spare is None, tier, road_minutes[sid], -(spare or 0), sid))
    ranked.sort()
    ids = [r[-1] for r in ranked]
    return (ids[0] if ids else None), (ids[1] if len(ids) > 1 else None)


def _path_minutes(route, minutes):
    return sum(minutes[a][b] for a, b in zip(route, route[1:]))


def order_stops(ids, minutes, counts, seats):
    """Pickup order for one van: (ordered ids, ids left for another van).
    minutes[i][j] is road time between points; index 0 is the van, ids[k] is index k+1.
    Nearest-neighbour picks the closest stop whose group still fits the seats, then 2-opt
    reverses segments while that shortens the (open) path. Plain heuristic: no optimality claim."""
    route, used, left = [0], 0, set(range(1, len(ids) + 1))
    while True:
        fits = [j for j in left if used + counts[j - 1] <= seats]
        if not fits:
            break
        nxt = min(fits, key=lambda j: (minutes[route[-1]][j], j))
        route.append(nxt)
        used += counts[nxt - 1]
        left.discard(nxt)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(route) - 1):
            for k in range(i + 1, len(route)):
                cand = route[:i] + route[i:k + 1][::-1] + route[k + 1:]
                if _path_minutes(cand, minutes) < _path_minutes(route, minutes):
                    route, improved = cand, True
    return [ids[j - 1] for j in route[1:]], [ids[j - 1] for j in sorted(left)]


RECHECK_BELOW_C = 10  # D-21
RECHECK_AFTER = timedelta(hours=2)  # D-21


def recheck_at(min_temp_c, refused_at):
    """When to look again at someone who refused to move, or None. Unknown forecast counts as cold (D-21)."""
    if min_temp_c is None or min_temp_c < RECHECK_BELOW_C:
        return refused_at + RECHECK_AFTER
    return None
