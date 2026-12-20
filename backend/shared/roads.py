"""Road travel times from Amazon Location (geo-routes route matrix)."""
UNREACHABLE = 10_000  # minutes; keeps unreachable pairs last without breaking the rules' arithmetic


def minutes_matrix(routes, origins, destinations):
    """origins/destinations: [(lat, lon)] -> minutes[i][j] by car on real roads."""
    out = routes.calculate_route_matrix(
        Origins=[{"Position": [lon, lat]} for lat, lon in origins],
        Destinations=[{"Position": [lon, lat]} for lat, lon in destinations],
        RoutingBoundary={"Unbounded": True}, TravelMode="Car")
    return [[UNREACHABLE if c.get("Error") or c.get("Duration") is None else round(c["Duration"] / 60, 1) for c in row]
            for row in out["RouteMatrix"]]
