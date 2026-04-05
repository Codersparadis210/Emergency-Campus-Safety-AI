# safety.py
import math
from typing import List, Tuple
from shapely.geometry import Point, LineString
import csv, os

CRIME_CSV = "data/crime_boston.csv"  # expected columns: lat,lon,severity (1-5)

def load_crime_points(path=CRIME_CSV):
    pts = []
    if not os.path.exists(path):
        return pts
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                lat = float(r.get("lat") or r.get("latitude"))
                lon = float(r.get("lon") or r.get("longitude"))
                sev = float(r.get("severity") or r.get("weight") or 1.0)
                pts.append((lat, lon, sev))
            except:
                continue
    return pts

def point_crime_score(point: Tuple[float,float], crime_points: List[Tuple[float,float,float]], radius_m=300):
    """
    Compute a local crime score for a point: sum(severity / distance_m^2) for incidents within radius.
    """
    score = 0.0
    for lat, lon, sev in crime_points:
        # approximate meters using degrees (~111000 m per degree)
        d_deg = math.hypot(point[0]-lat, point[1]-lon)
        d_m = d_deg * 111000
        if d_m <= radius_m and d_m > 0:
            score += sev / (d_m**2)
        elif d_m == 0:
            score += sev / 1.0
    return score

def route_safety_score(route_coords: List[Tuple[float,float]], crime_points: List[Tuple[float,float,float]]):
    """
    Sample route at N points, compute aggregated crime exposure, normalize to 0-100 (higher is safer).
    """
    if not route_coords:
        return 0
    line = LineString([(c[1], c[0]) for c in route_coords])  # shapely uses (x,y)=lon,lat
    length_deg = line.length
    # sample ~ every 50 points or 20 samples
    n = min(max(int(len(route_coords)/5), 10), 200)
    total = 0.0
    for i in range(n):
        t = i / max(n-1,1)
        pt = line.interpolate(t, normalized=True)
        lat, lon = pt.y, pt.x
        total += point_crime_score((lat, lon), crime_points)
    avg = total / n if n else total
    # convert to safety score: lower avg -> higher safety
    # use a heuristic scaling
    score = max(0.0, min(100.0, 100.0 - (avg * 1e6)))  # scale factor tuned for sample data
    return round(score, 1)
