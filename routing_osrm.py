# routing_osrm.py  — SafeWalk v4.0
"""
Dual-track routing strategy:
  SHORTEST  — OSRM foot  (pure shortest-distance, real road network)
  SAFEST    — best of all alternatives ranked by crime score

Providers tried in order: OSRM -> Valhalla -> GraphHopper -> Overpass -> Local
Both routes cached independently so they never collide.
"""

import os, json, math, hashlib, random, heapq
from pathlib import Path
from typing import Tuple, Dict, Any, List
import requests

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)
TIMEOUT = 12

CRIME_ZONES = [
    {"lat": 42.3290, "lng": -71.0840, "r": 420, "level": "high"},
    {"lat": 42.3320, "lng": -71.0780, "r": 360, "level": "high"},
    {"lat": 42.3350, "lng": -71.0640, "r": 300, "level": "medium"},
    {"lat": 42.3620, "lng": -71.0600, "r": 280, "level": "medium"},
    {"lat": 42.3500, "lng": -71.0590, "r": 320, "level": "medium"},
    {"lat": 42.3400, "lng": -71.0550, "r": 310, "level": "high"},
    {"lat": 42.3640, "lng": -71.0200, "r": 260, "level": "medium"},
    {"lat": 42.3260, "lng": -71.1080, "r": 340, "level": "medium"},
    {"lat": 42.3030, "lng": -71.0610, "r": 310, "level": "high"},
    {"lat": 42.3080, "lng": -71.0780, "r": 280, "level": "high"},
    {"lat": 42.2960, "lng": -71.0600, "r": 260, "level": "medium"},
    {"lat": 42.3710, "lng": -71.0390, "r": 240, "level": "medium"},
    {"lat": 42.2830, "lng": -71.0900, "r": 300, "level": "high"},
    {"lat": 42.3150, "lng": -71.0570, "r": 270, "level": "high"},
]

def _haversine(lat1, lon1, lat2, lon2):
    R = 6371000.0; p = math.pi / 180
    a = (math.sin((lat2-lat1)*p/2)**2 +
         math.cos(lat1*p)*math.cos(lat2*p)*math.sin((lon2-lon1)*p/2)**2)
    return 2 * R * math.asin(math.sqrt(max(0, min(1, a))))

def _crime_score(coords):
    if not coords: return 0.0
    score = 0.0
    step  = max(1, len(coords)//60)
    for lat, lon in coords[::step]:
        for z in CRIME_ZONES:
            d = _haversine(lat, lon, z["lat"], z["lng"])
            if d < z["r"]:
                w = 4.0 if z["level"] == "high" else 1.5
                score += w * (1.0 - d / z["r"])
    return round(score, 4)

def _path_distance(coords):
    if len(coords) < 2: return 0
    return sum(_haversine(coords[i][0], coords[i][1],
                          coords[i+1][0], coords[i+1][1])
               for i in range(len(coords)-1))

# ── Cache ──────────────────────────────────────────────────────────────────────

def _ckey(origin, dest, tag):
    s = f"{origin[0]:.5f},{origin[1]:.5f}-{dest[0]:.5f},{dest[1]:.5f}-{tag}"
    return hashlib.sha256(s.encode()).hexdigest()[:16]

def _save(origin, dest, tag, data):
    try:
        with open(CACHE_DIR / f"{_ckey(origin,dest,tag)}.json", "w") as f:
            json.dump(data, f)
    except Exception: pass

def _load(origin, dest, tag):
    p = CACHE_DIR / f"{_ckey(origin,dest,tag)}.json"
    if p.exists():
        try:
            with open(p) as f: d = json.load(f)
            if d.get("geometry"):
                d["crime_score"] = _crime_score(d["geometry"])
            return d
        except Exception: pass
    return None

# Legacy compat
def load_route_cache(origin, destination, profile, provider=None):
    s = _load(origin, destination, "shortest")
    sf = _load(origin, destination, "safest")
    if s and sf:
        return {"shortest": s, "safest": sf}
    return None

# ── OSRM ───────────────────────────────────────────────────────────────────────

def _try_osrm(origin, destination, profile="foot"):
    lat1, lon1 = origin; lat2, lon2 = destination
    base = os.environ.get("OSRM_BASE", "https://router.project-osrm.org")
    url  = (f"{base}/route/v1/{profile}/{lon1},{lat1};{lon2},{lat2}"
            f"?overview=full&geometries=geojson&steps=false&alternatives=3")
    r = requests.get(url, headers={"User-Agent":"SafeWalk/4.0"}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"OSRM {data.get('code')}")
    out = []
    for route in data["routes"]:
        geom = route.get("geometry", {})
        raw  = geom.get("coordinates", []) if isinstance(geom, dict) else []
        coords = [(c[1], c[0]) for c in raw]
        if len(coords) >= 2:
            out.append({"geometry": coords,
                        "distance_m": route.get("distance", 0),
                        "duration_s": route.get("duration", 0)})
    return out

# ── Valhalla ───────────────────────────────────────────────────────────────────

def _decode_poly(enc, prec=6):
    res=[]; idx=lat=lon=0
    while idx < len(enc):
        b=shift=rv=0
        while True:
            b=ord(enc[idx])-63; idx+=1; rv|=(b&0x1F)<<shift; shift+=5
            if b < 0x20: break
        dlat = ~(rv>>1) if rv&1 else rv>>1; lat+=dlat
        b=shift=rv=0
        while True:
            b=ord(enc[idx])-63; idx+=1; rv|=(b&0x1F)<<shift; shift+=5
            if b < 0x20: break
        dlon = ~(rv>>1) if rv&1 else rv>>1; lon+=dlon
        res.append((lat/10**prec, lon/10**prec))
    return res

def _try_valhalla(origin, destination, profile="pedestrian"):
    lat1,lon1=origin; lat2,lon2=destination
    body = {"locations":[{"lat":lat1,"lon":lon1},{"lat":lat2,"lon":lon2}],
            "costing":profile,"directions_options":{"units":"km"},"alternates":3}
    r = requests.post("https://valhalla1.openstreetmap.de/route",
                      json=body,
                      headers={"Content-Type":"application/json","User-Agent":"SafeWalk/4.0"},
                      timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    out  = []
    for trip in ([data.get("trip")] + data.get("alternates",[])):
        if not trip: continue
        coords = []
        for leg in trip.get("legs",[]):
            s = leg.get("shape","")
            if s: coords.extend(_decode_poly(s))
        if len(coords) < 2: continue
        sm = trip.get("summary",{})
        out.append({"geometry":coords,
                    "distance_m":sm.get("length",0)*1000,
                    "duration_s":sm.get("time",0)})
    return out

# ── GraphHopper ────────────────────────────────────────────────────────────────

def _try_graphhopper(origin, destination, profile="foot"):
    lat1,lon1=origin; lat2,lon2=destination
    params = {"point":[f"{lat1},{lon1}",f"{lat2},{lon2}"],
              "profile":profile,"locale":"en","calc_points":"true",
              "instructions":"false","points_encoded":"false",
              "alternative_route.max_paths":3,
              "key":os.environ.get("GRAPHHOPPER_KEY","")}
    r = requests.get("https://graphhopper.com/api/1/route",
                     params=params,
                     headers={"User-Agent":"SafeWalk/4.0"},
                     timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    out  = []
    for path in data.get("paths",[]):
        pts = path.get("points",{}).get("coordinates",[])
        coords = [(p[1],p[0]) for p in pts if len(p)>=2]
        if len(coords) >= 2:
            out.append({"geometry":coords,
                        "distance_m":path.get("distance",0),
                        "duration_s":path.get("time",0)/1000.0})
    return out

# ── Overpass A* ────────────────────────────────────────────────────────────────

def _try_overpass_route(origin, destination):
    lat1,lon1=origin; lat2,lon2=destination
    mn_lat=min(lat1,lat2)-0.02; mx_lat=max(lat1,lat2)+0.02
    mn_lon=min(lon1,lon2)-0.02; mx_lon=max(lon1,lon2)+0.02
    ck = f"osm_{mn_lat:.4f}_{mn_lon:.4f}_{mx_lat:.4f}_{mx_lon:.4f}"
    cp = CACHE_DIR / f"{ck}.json"
    osm_data = None
    if cp.exists():
        try:
            with open(cp) as f: osm_data = json.load(f)
        except Exception: pass
    if not osm_data:
        q = (f'[out:json][timeout:25];(way["highway"~"^(primary|secondary|tertiary|'
             f'residential|footway|path|pedestrian|living_street|unclassified)$"]'
             f'({mn_lat},{mn_lon},{mx_lat},{mx_lon}););out body;>;out skel qt;')
        resp = requests.post("https://overpass-api.de/api/interpreter",
                             data=q, headers={"User-Agent":"SafeWalk/4.0"}, timeout=30)
        resp.raise_for_status()
        osm_data = resp.json()
        with open(cp,"w") as f: json.dump(osm_data, f)
    nodes = {el["id"]:(el["lat"],el["lon"])
             for el in osm_data.get("elements",[]) if el["type"]=="node"}
    adj = {}
    for el in osm_data.get("elements",[]):
        if el["type"]=="way":
            nd = el.get("nodes",[])
            for i in range(len(nd)-1):
                a,b = nd[i],nd[i+1]
                if a in nodes and b in nodes:
                    d = _haversine(*nodes[a],*nodes[b])
                    adj.setdefault(a,[]).append((b,d))
                    adj.setdefault(b,[]).append((a,d))
    if not adj: return []
    def nearest(lat,lon):
        return min(nodes, key=lambda n: _haversine(lat,lon,nodes[n][0],nodes[n][1]))
    s = nearest(lat1,lon1); e = nearest(lat2,lon2)
    el,eln = nodes[e]
    heap=[( 0,0,s,[s])]; visited={}
    while heap:
        f,g,cur,path = heapq.heappop(heap)
        if cur in visited: continue
        visited[cur]=g
        if cur==e:
            coords=[nodes[n] for n in path if n in nodes]
            dist=_path_distance(coords)
            return [{"geometry":coords,"distance_m":dist,"duration_s":dist/1.4}]
        for nb,ed in adj.get(cur,[]):
            if nb not in visited:
                ng=g+ed; h=_haversine(nodes[nb][0],nodes[nb][1],el,eln)
                heapq.heappush(heap,(ng+h,ng,nb,path+[nb]))
    return []

# ── Smart crime-avoiding local route (offline only) ────────────────────────────

def _smart_local_route(origin, destination, crime_avoidance=0.0, seed_offset=0):
    lat1,lon1=origin; lat2,lon2=destination
    dlat=lat2-lat1; dlon=lon2-lon1
    total=_haversine(lat1,lon1,lat2,lon2)
    if total < 10: return [(lat1,lon1),(lat2,lon2)]
    n = max(16, min(80, int(total/60)))
    rng = random.Random(int((lat1+lat2+seed_offset)*10000) % 999983)
    pts = [(lat1,lon1)]
    for i in range(1,n):
        t = i/n
        blat = lat1+dlat*t; blon = lon1+dlon*t
        pl = -dlon/(abs(dlat)+abs(dlon)+1e-9)*0.001
        pp =  dlat/(abs(dlat)+abs(dlon)+1e-9)*0.001
        j  = math.sin(t*math.pi)*(rng.random()-0.5)*0.003
        clat = blat+pl*j*10; clon = blon+pp*j*10
        if crime_avoidance > 0:
            pushlat=pushlon=0.0
            for z in CRIME_ZONES:
                d = _haversine(clat,clon,z["lat"],z["lng"])
                if d < z["r"]*2.5 and d > 0:
                    f = crime_avoidance*(z["r"]*2.5-d)/(z["r"]*2.5)
                    if z["level"]=="high": f*=3.0
                    pushlat += (clat-z["lat"])/d*f*0.004
                    pushlon += (clon-z["lng"])/d*f*0.004
            clat+=pushlat; clon+=pushlon
        g=0.0003
        clat=round(clat/g)*g; clon=round(clon/g)*g
        pts.append((clat,clon))
    pts.append((lat2,lon2))
    for _ in range(4):
        if len(pts)<=2: break
        new=[pts[0]]
        for i in range(1,len(pts)-1):
            new.append(((pts[i-1][0]+pts[i][0]*2+pts[i+1][0])/4,
                        (pts[i-1][1]+pts[i][1]*2+pts[i+1][1])/4))
        new.append(pts[-1]); pts=new
    return pts

# ── Public API ─────────────────────────────────────────────────────────────────

def get_both_routes(origin, destination, profile="foot", progress_callback=None):
    """
    Returns:
      {"shortest": {...}, "safest": {...}, "source": str}

    SHORTEST = minimum-distance real road route (OSRM primary)
    SAFEST   = minimum crime-score route that takes a DIFFERENT path than shortest
    """
    def cb(msg):
        if progress_callback: progress_callback(msg)

    # Independent cache lookup
    cs = _load(origin, destination, "shortest")
    cf = _load(origin, destination, "safest")
    if cs and cf:
        cb("Using cached routes")
        return {"shortest": cs, "safest": cf, "source": "cache"}

    all_routes: List[Dict] = []
    source = "local"

    # ── 1. OSRM — always try first, gives up to 3 alternatives ───────────────
    cb("Fetching shortest route (OSRM)…")
    try:
        osrm = _try_osrm(origin, destination, "foot")
        valid = [r for r in osrm if len(r.get("geometry",[])) >= 2]
        for r in valid: r["crime_score"] = _crime_score(r["geometry"])
        all_routes.extend(valid)
        source = "osrm"
        cb(f"✓ OSRM: {len(valid)} route(s)")
    except Exception as e:
        cb(f"OSRM failed: {str(e)[:55]}")

    # ── 2. Valhalla — different algorithm, yields different paths ─────────────
    cb("Fetching alternatives (Valhalla)…")
    try:
        val = _try_valhalla(origin, destination, "pedestrian")
        valid = [r for r in val if len(r.get("geometry",[])) >= 2]
        for r in valid: r["crime_score"] = _crime_score(r["geometry"])
        all_routes.extend(valid)
        if source == "local": source = "valhalla"
        cb(f"✓ Valhalla: {len(valid)} route(s)")
    except Exception as e:
        cb(f"Valhalla failed: {str(e)[:55]}")

    # ── 3. GraphHopper if <3 routes so far ───────────────────────────────────
    if len(all_routes) < 3:
        cb("Trying GraphHopper…")
        try:
            gh = _try_graphhopper(origin, destination, "foot")
            valid = [r for r in gh if len(r.get("geometry",[])) >= 2]
            for r in valid: r["crime_score"] = _crime_score(r["geometry"])
            all_routes.extend(valid)
            if source == "local": source = "graphhopper"
            cb(f"✓ GraphHopper: {len(valid)} route(s)")
        except Exception as e:
            cb(f"GraphHopper failed: {str(e)[:55]}")

    # ── 4. Overpass A* as last real-road resort ───────────────────────────────
    if not all_routes:
        cb("Trying Overpass OSM…")
        try:
            ovr = _try_overpass_route(origin, destination)
            valid = [r for r in ovr if len(r.get("geometry",[])) >= 2]
            for r in valid: r["crime_score"] = _crime_score(r["geometry"])
            all_routes.extend(valid)
            if source == "local": source = "overpass"
            cb(f"✓ Overpass: {len(valid)} route(s)")
        except Exception as e:
            cb(f"Overpass failed: {str(e)[:55]}")

    # ── 5. Offline local fallback ─────────────────────────────────────────────
    if not all_routes:
        cb("All providers offline — using local approximation")
        sc = _smart_local_route(origin, destination, 0.0, 0)
        sd = _path_distance(sc)
        r0 = {"geometry":sc,"distance_m":sd,"duration_s":sd/1.4,"crime_score":_crime_score(sc)}
        all_routes.append(r0)
        source = "local"

    # ── Select SHORTEST: minimum distance ─────────────────────────────────────
    shortest = min(all_routes, key=lambda x: x["distance_m"])

    # ── Select SAFEST: minimum crime, must differ from shortest ───────────────
    def midpoint(r):
        g = r.get("geometry", [])
        return g[len(g)//2] if len(g) >= 2 else (0, 0)

    def mid_dist(r1, r2):
        m1 = midpoint(r1); m2 = midpoint(r2)
        return _haversine(m1[0], m1[1], m2[0], m2[1])

    sorted_safe = sorted(all_routes, key=lambda x: x["crime_score"])
    safest = None
    for candidate in sorted_safe:
        if mid_dist(candidate, shortest) > 100:   # must diverge by >100m at midpoint
            safest = candidate
            break

    # 🔧 CHANGED: safest now always a REAL provider route if any exist
    if safest is None:
        cb("No diverging route found — using lowest-crime real route")
        safest = sorted_safe[0]

    # Cache both independently
    _save(origin, destination, "shortest", shortest)
    _save(origin, destination, "safest",   safest)

    return {"shortest": shortest, "safest": safest, "source": source}

def osrm_route_with_cache(origin, destination, profile="foot"):
    try:
        res = get_both_routes(origin, destination, profile)
        return res.get("shortest") or res.get("safest")
    except Exception:
        coords = _smart_local_route(origin, destination)
        dist = _path_distance(coords)
        return {"geometry":coords,"distance_m":dist,"duration_s":dist/1.4}
