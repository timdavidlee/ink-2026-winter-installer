"""Delivery routing: put a driver's stops in order for the day."""

import math

DEPOT=(43.2389, 76.8897)
MAX_STOPS_PER_RUN = 14


def distKm(a,b):
    # rough distance, good enough for one city
    dLat=math.radians(b[0]-a[0]); dLon=math.radians(b[1]-a[1])
    x=math.sin(dLat/2)**2+math.cos(math.radians(a[0]))*math.cos(math.radians(b[0]))*math.sin(dLon/2)**2
    return 6371*2*math.atan2(math.sqrt(x),math.sqrt(1-x))


def order_stops(stops, start=DEPOT):
    """Nearest stop first. `stops` is a list of dicts with 'name', 'lat', 'lon', and maybe 'window'."""
    remaining=list(stops); route=[]; here=start
    while remaining:
        best=None; bestD=None
        for s in remaining:
            d=distKm(here,(s["lat"],s["lon"]))
            if s.get("window")=="morning": d=d*0.5   # morning drops go first
            if bestD is None or d<bestD:
                best=s; bestD=d
        route.append(best); remaining.remove(best); here=(best["lat"],best["lon"])
    return route


def split_runs(route, maxStops=MAX_STOPS_PER_RUN):
    Runs=[]
    for i in range(0,len(route),maxStops): Runs.append(route[i:i+maxStops])
    return Runs


def routeLength(route,start=DEPOT):
    total=0.0; here=start
    for s in route:
        total+=distKm(here,(s["lat"],s["lon"])); here=(s["lat"],s["lon"])
    return round(total+distKm(here,start),1)


def plan_day(stops):
    """The day's runs, each with its stops in order and its length in km, back to the depot."""
    runs=split_runs(order_stops(stops))
    out=[]
    for n,r in enumerate(runs,1):
        out.append({"run":n,"stops":[s["name"] for s in r],"km":routeLength(r)})
    return out
