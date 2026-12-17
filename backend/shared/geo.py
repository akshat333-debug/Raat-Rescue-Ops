"""Delhi bounds and landmark geocoding with Amazon Location (geo-places). Used by the API and pipeline/geocheck.py."""
DELHI = (28.40, 28.89, 76.83, 77.35)  # lat_min, lat_max, lon_min, lon_max (NCT of Delhi, loose)


def in_delhi(lat, lon):
    return DELHI[0] <= lat <= DELHI[1] and DELHI[2] <= lon <= DELHI[3]


def geocode(places, name, min_score=0.0):
    """(lat, lon, matched title) of a place name inside Delhi, or None.
    min_score drops weak guesses: on Dec 17 nonsense ("asdfgh qwerty", "Sydney Opera House") scored 0.73-0.75
    and real Delhi landmarks 0.95-1.0, so the API uses 0.85 (a spot check, not an eval)."""
    r = places.geocode(QueryText=f"{name}, Delhi, India", Filter={"IncludeCountries": ["IND"]}, MaxResults=1)
    items = r.get("ResultItems", [])
    if items and items[0].get("MatchScores", {}).get("Overall", 0) >= min_score:
        lon, lat = items[0]["Position"]
        if in_delhi(lat, lon):
            return lat, lon, items[0].get("Title", "")
    return None
