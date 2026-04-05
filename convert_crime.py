# convert_crime.py
"""
Robust CSV/GeoJSON -> data/crime_boston.json converter.

Behavior:
- If input is GeoJSON/JSON, extracts coordinates and writes JSON.
- If input is CSV with leading/trailing garbage, finds the header row,
  detects delimiter, and writes a cleaned CSV containing only rows
  where lat/lon parse as floats.
- Writes data/crime_boston.json as list of [lat, lon, severity].

Usage:
  1) Place your downloaded CSV at data/crime_boston.csv
  2) Run: python convert_crime.py
"""

import csv
import json
import sys
from pathlib import Path
from typing import Optional, List

import pandas as pd

IN = Path("data/crime_boston.csv")
OUT = Path("data/crime_boston.json")
TMP = Path("data/crime_boston.cleaned.csv")

if not IN.exists():
    print("Input CSV not found:", IN)
    sys.exit(1)

def try_parse_json(path: Path) -> Optional[List[List[float]]]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            j = json.load(f)
        records = []
        if isinstance(j, dict) and "features" in j:
            for feat in j["features"]:
                geom = feat.get("geometry", {})
                props = feat.get("properties", {})
                if geom and geom.get("coordinates"):
                    coords = geom["coordinates"]
                    lon, lat = coords[0], coords[1]
                    sev = props.get("severity") or props.get("weight") or 1.0
                    records.append([float(lat), float(lon), float(sev)])
            if records:
                return records
        if isinstance(j, list):
            out = []
            for rec in j:
                if isinstance(rec, (list, tuple)) and len(rec) >= 2:
                    lat = float(rec[0]); lon = float(rec[1]); sev = float(rec[2]) if len(rec) > 2 else 1.0
                    out.append([lat, lon, sev])
                elif isinstance(rec, dict):
                    lat = rec.get("lat") or rec.get("latitude") or rec.get("y")
                    lon = rec.get("lon") or rec.get("longitude") or rec.get("x")
                    if lat is not None and lon is not None:
                        out.append([float(lat), float(lon), float(rec.get("severity") or 1.0)])
            if out:
                return out
    except Exception:
        pass
    return None

def find_header_index(path: Path, max_lines: int = 2000) -> Optional[int]:
    lat_candidates = ("latitude","lat","y")
    lon_candidates = ("longitude","lon","x")
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for i, raw in enumerate(f):
            line = raw.strip().lower()
            if any(c in line for c in lat_candidates) and any(c in line for c in lon_candidates):
                return i
            if ("," in line) or (";" in line) or ("\t" in line):
                tokens = [t.strip().strip('"').strip("'") for t in line.replace("\t",",").replace(";",",").split(",")]
                low = [t.lower() for t in tokens]
                if any(c in low for c in lat_candidates) and any(c in low for c in lon_candidates):
                    return i
            if i >= max_lines:
                break
    return None

def detect_delimiter(sample_lines: List[str]) -> str:
    sample = "\n".join(sample_lines)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=[",",";","\t","|"])
        return dialect.delimiter
    except Exception:
        # fallback heuristics
        if sample.count(",") >= sample.count(";") and sample.count(",") >= sample.count("\t"):
            return ","
        if sample.count(";") >= sample.count(",") and sample.count(";") >= sample.count("\t"):
            return ";"
        if sample.count("\t") >= sample.count(",") and sample.count("\t") >= sample.count(";"):
            return "\t"
    return ","

def write_cleaned_and_filter(path: Path, header_idx: int, delimiter: str) -> Optional[List[str]]:
    """
    Writes TMP starting at header_idx, but only keeps rows where lat/lon parse as floats.
    Returns header tokens list or None on failure.
    """
    with open(path, "r", encoding="utf-8", errors="ignore") as src:
        lines = src.readlines()

    if header_idx < 0 or header_idx >= len(lines):
        return None

    header_line = lines[header_idx].rstrip("\r\n")
    # write header first
    TMP.parent.mkdir(parents=True, exist_ok=True)
    with open(TMP, "w", encoding="utf-8") as dst:
        dst.write(header_line + "\n")
        # detect header columns
        header_tokens = [t.strip().strip('"').strip("'") for t in header_line.split(delimiter)]
        # find lat/lon column indices
        low = [t.lower() for t in header_tokens]
        lat_idx = None
        lon_idx = None
        for name in ("latitude","lat","y"):
            if name in low:
                lat_idx = low.index(name)
                break
        for name in ("longitude","lon","x"):
            if name in low:
                lon_idx = low.index(name)
                break
        # if we can't find lat/lon in header, still write all lines (pandas will try)
        for raw in lines[header_idx+1:]:
            row = raw.rstrip("\r\n")
            # quick skip: ignore obvious metadata lines
            if row.strip().startswith("edge_all_open_tabs") or row.strip().startswith("edge_all_open_tabs") or row.strip().startswith("edge_"):
                continue
            # split and check field count
            parts = row.split(delimiter)
            if lat_idx is not None and lon_idx is not None:
                if len(parts) <= max(lat_idx, lon_idx):
                    # malformed row, skip
                    continue
                # try parse lat/lon
                try:
                    lat_s = parts[lat_idx].strip().strip('"').strip("'")
                    lon_s = parts[lon_idx].strip().strip('"').strip("'")
                    # some CSVs have lat/lon swapped or empty; attempt float conversion
                    lat_v = float(lat_s)
                    lon_v = float(lon_s)
                    # row looks valid; write it
                    dst.write(row + "\n")
                except Exception:
                    # skip rows that don't parse
                    continue
            else:
                # no lat/lon indices found; keep rows that have at least 2 fields
                if len(parts) >= 2:
                    dst.write(row + "\n")
    # return header tokens for downstream detection
    return [t.strip().strip('"').strip("'") for t in header_tokens]

def normalize_and_export_from_tmp(out_path: Path) -> bool:
    # try to read TMP with pandas and detect lat/lon columns
    try:
        df = pd.read_csv(TMP, low_memory=False)
    except Exception as e:
        # try python engine
        try:
            df = pd.read_csv(TMP, engine="python")
        except Exception as e2:
            print("pandas failed to read cleaned CSV:", e2)
            print("Open data/crime_boston.cleaned.csv and inspect header/rows.")
            return False
    cols = list(df.columns)
    low = [c.lower() for c in cols]
    lat_col = None
    lon_col = None
    for name in ("latitude","lat","y"):
        if name in low:
            lat_col = cols[low.index(name)]
            break
    for name in ("longitude","lon","x"):
        if name in low:
            lon_col = cols[low.index(name)]
            break
    if not lat_col or not lon_col:
        print("Could not find latitude/longitude columns in cleaned CSV. Columns found:", cols)
        return False
    out = []
    for _, r in df.dropna(subset=[lat_col, lon_col]).iterrows():
        try:
            lat = float(r[lat_col]); lon = float(r[lon_col])
        except Exception:
            continue
        sev = 1.0
        for candidate in ("severity","weight","offense_code","offense"):
            if candidate in low:
                try:
                    sev = float(r[cols[low.index(candidate)]])
                    break
                except Exception:
                    pass
        out.append([lat, lon, sev])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print("Saved", len(out), "points to", out_path)
    return True

# 1) Try JSON/GeoJSON parse first
json_try = try_parse_json(IN)
if json_try:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(json_try, f)
    print("Input parsed as JSON/GeoJSON. Saved", len(json_try), "points to", OUT)
    sys.exit(0)

# 2) Find header line
header_idx = find_header_index(IN)
if header_idx is None:
    print("Could not automatically detect header line. Please open data/crime_boston.csv and remove any non-CSV leading lines, or paste the first 120 lines here for assistance.")
    sys.exit(1)

# 3) Prepare sample and detect delimiter
with open(IN, "r", encoding="utf-8", errors="ignore") as f:
    sample_lines = [next(f) for _ in range(min(40, sum(1 for _ in open(IN, 'r', encoding='utf-8', errors='ignore'))))] if True else []
# safer: read a block for sniffing
with open(IN, "r", encoding="utf-8", errors="ignore") as f:
    sample_block = []
    for i, line in enumerate(f):
        if i >= header_idx and i < header_idx + 40:
            sample_block.append(line)
        if i >= header_idx + 40:
            break
if not sample_block:
    sample_block = ["\n"]
delimiter = detect_delimiter(sample_block)

# 4) Write cleaned file and filter rows
header_tokens = write_cleaned_and_filter(IN, header_idx, delimiter)
if header_tokens is None:
    print("Failed to write cleaned CSV. Header index out of range.")
    sys.exit(1)

# 5) Normalize and export
ok = normalize_and_export_from_tmp(OUT)
if not ok:
    print("Conversion failed. If this persists, open data/crime_boston.cleaned.csv and paste the first 120 lines here.")
    sys.exit(1)

# 6) cleanup
try:
    TMP.unlink(missing_ok=True)
except Exception:
    pass
