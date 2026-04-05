# download_crime.py
import os, requests, json, sys
OUT_DIR = "data"
os.makedirs(OUT_DIR, exist_ok=True)
OUT_CSV = os.path.join(OUT_DIR, "crime_boston.csv")

# Try to download from Analyze Boston dataset page (user must confirm)
# If this fails, the script will exit and you should download manually.
DATASET_PAGE = "https://data.boston.gov/dataset/crime-incident-reports-august-2015-to-date"
print("Please download the CSV from the Analyze Boston page and save as:", OUT_CSV)
print("If you want automatic download, paste the direct CSV URL here (or press Enter to skip):")
url = input("CSV URL: ").strip()
if not url:
    print("Skipping automatic download. Place CSV at", OUT_CSV, "and run convert_crime.py")
    sys.exit(0)
try:
    r = requests.get(url, stream=True, timeout=30)
    r.raise_for_status()
    with open(OUT_CSV, "wb") as f:
        for chunk in r.iter_content(32768):
            f.write(chunk)
    print("Downloaded CSV to", OUT_CSV)
except Exception as e:
    print("Download failed:", e)
    print("Please download manually from the Analyze Boston dataset page and save as", OUT_CSV)
    sys.exit(1)
