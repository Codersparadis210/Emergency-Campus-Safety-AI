# transit_gtfs.py
"""
Simple GTFS static reader to compute schedule-based transit options.
This is a minimal example: for production use, use a GTFS library (partridge, gtfs-kit).
Place GTFS zip in data/gtfs/agency.zip and unzip to data/gtfs/agency/
"""

import os, zipfile, csv
from datetime import datetime, timedelta
from typing import List, Dict, Tuple

GTFS_DIR = "data/gtfs/mbta"  # unzip MBTA GTFS here

def load_stop_times(gtfs_dir=GTFS_DIR):
    stop_times = []
    path = os.path.join(gtfs_dir, "stop_times.txt")
    if not os.path.exists(path):
        return stop_times
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            stop_times.append(row)
    return stop_times

def find_nearest_stop(lat: float, lon: float, stops_file=None):
    # naive linear scan; for production use spatial index
    import math
    if stops_file is None:
        stops_file = os.path.join(GTFS_DIR, "stops.txt")
    best = None
    with open(stops_file, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for r in reader:
            s_lat = float(r['stop_lat']); s_lon = float(r['stop_lon'])
            d = math.hypot(s_lat - lat, s_lon - lon)
            if best is None or d < best[0]:
                best = (d, r)
    return best[1] if best else None

def estimate_transit_options(origin: Tuple[float,float], destination: Tuple[float,float], depart_time: datetime):
    """
    Very simple: find nearest stops to origin/destination, then look for trips in stop_times that connect.
    Returns list of candidate options with estimated total duration (walk + wait + in-vehicle).
    """
    # This is a simplified placeholder. Real GTFS routing requires building a timetable graph.
    origin_stop = find_nearest_stop(origin[0], origin[1])
    dest_stop = find_nearest_stop(destination[0], destination[1])
    if not origin_stop or not dest_stop:
        return []
    # For demo: return a mock option
    return [{
        "mode": "transit",
        "origin_stop": origin_stop.get("stop_name"),
        "dest_stop": dest_stop.get("stop_name"),
        "eta_minutes": 25,
        "walk_minutes": 5,
        "in_vehicle_minutes": 15,
        "transfers": 0
    }]
