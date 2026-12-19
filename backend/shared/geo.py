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


def places(client, text, n=5):
    """Up to n places in Delhi matching a typed landmark, each with its area, for the spotter to pick from.
    Geocode returns one guess and "Jama Masjid" alone came back as a different mosque 10 km away (D-44);
    search_text lists the candidates instead."""
    r = client.search_text(QueryText=text, MaxResults=n,
                           Filter={"BoundingBox": [DELHI[2], DELHI[0], DELHI[3], DELHI[1]], "IncludeCountries": ["IND"]})
    out = []
    for i in r.get("ResultItems", []):
        lon, lat = i["Position"]
        if not in_delhi(lat, lon):
            continue
        a = i.get("Address", {})
        area = [x for x in (a.get("District"), a.get("SubDistrict")) if x and x not in i.get("Title", "")]
        out.append({"name": i.get("Title", ""), "area": ", ".join(area), "lat": lat, "lon": lon})
    return out


def near(client, lat, lon):
    """'Street, area' of the nearest address, for GPS-only reports, so crews get a name and not just a dot."""
    items = client.reverse_geocode(QueryPosition=[lon, lat], MaxResults=1).get("ResultItems", [])
    if not items:
        return None
    i, a = items[0], items[0].get("Address", {})
    # a street result's title is the street; an address point's title is the whole address line, too long for a card
    first = i.get("Title") if i.get("PlaceType") == "Street" else a.get("Street") or a.get("SubDistrict")
    return ", ".join(dict.fromkeys(p for p in (first, a.get("District")) if p)) or None
