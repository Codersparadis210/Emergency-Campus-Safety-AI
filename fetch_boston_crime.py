# fetch_boston_crime.py
import os, json, requests
from pathlib import Path

OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)
OUT_FILE = OUT / "crime_boston.json"

print("This helper attempts to download a CSV/GeoJSON if you provide a direct URL.")
print("If you already downloaded the CSV from Analyze Boston, place it at data/crime_boston.csv and run convert_crime.py")

url = input("Paste direct CSV or GeoJSON URL (or press Enter to skip): ").strip()
if not url:
    print("No URL provided. Place CSV at data/crime_boston.csv and run convert_crime.py")
    raise SystemExit(0)

try:
    r = requests.get(url, stream=True, timeout=30)
    r.raise_for_status()
    tmp = OUT / "crime_download.tmp"
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(32768):
            f.write(chunk)
    # Try to parse as JSON first
    try:
        j = json.load(open(tmp, "r", encoding="utf-8"))
        # try to extract features or records
        records = []
        if isinstance(j, dict) and "features" in j:
            for f in j["features"]:
                geom = f.get("geometry", {})
                props = f.get("properties", {})
                if geom and geom.get("coordinates"):
                    lon, lat = geom["coordinates"][:2]
                    sev = props.get("severity", 1)
                    records.append([lat, lon, sev])
        else:
            # fallback: save raw and ask user to convert
            print("Downloaded JSON saved to", tmp, "but automatic parsing failed. Please convert manually.")
            tmp.rename(OUT / "crime_boston.json")
            raise SystemExit(0)
        with open(OUT_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f)
        print("Saved", len(records), "crime points to", OUT_FILE)
    except Exception:
        # assume CSV
        csv_path = OUT / "crime_boston.csv"
        tmp.rename(csv_path)
        print("Downloaded CSV to", csv_path, ". Now run convert_crime.py to create JSON.")
except Exception as e:
    print("Download failed:", e)
    print("Please download manually from Analyze Boston and save as data/crime_boston.csv")
