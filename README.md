# SafeWalk — Campus Safety AI v3.0
### Simmons University, Boston MA  ·  SharkHack 2026

---

## What's New in v3.0

| # | Feature | Status |
|---|---------|--------|
| 1 | **AI Chat powered by Claude API** | ✅ Real AI (falls back to offline mode) |
| 2 | **Emergency Alarm Button** | ✅ Flashing red screen + siren + location share |
| 3 | **Distress Mode** | ✅ Black screen, silent recording, safe word exit |
| 4 | **Contact Nearest Police Patrol** | ✅ With live status: Contacted → En Route → Arrived |
| 5 | **Nearby Emergency Services** | ✅ Hospitals, police, fire, campus security on map |
| 6 | **Fake Call Bug Fixed** | ✅ No freezing, close button works, responsive UI |
| 7 | **Expanded Crime Zones** | ✅ 35+ zones across Massachusetts |
| 8 | **Route Accuracy** | ✅ Multi-provider (OSRM → Valhalla → Local fallback) |

---

## Core Features

| Feature | Description |
|---------|-------------|
| 🗺 **Smart Routing** | Shortest + Safest route via real road networks (OSRM) |
| 🛡 **Walk With Me** | AI monitors pace, stops, route deviation |
| 🆘 **SOS Panic Button** | One-tap 911 + Campus Security alert |
| 📞 **Fake Call** | Simulates incoming call — fixed, fully responsive |
| 🔔 **Emergency Alarm** | Loud siren, flashing red screen, location broadcast |
| 🔴 **Distress Mode** | Hidden black screen, silent recording; exit via safe word |
| 🚓 **Contact Police** | Notifies nearest patrol with live status updates |
| 🏥 **Emergency Services** | Hospitals, police, fire stations shown on map |
| ⏱ **Check-In Timer** | Auto-alerts contacts if you don't check in |
| 📡 **Journey Share** | Share route + ETA with trusted contacts |
| 🤖 **AI Safety Chat** | Powered by Claude API with offline fallback |
| 📊 **Safety Score** | Live area risk score based on crime zones |

---

## Setup

```bash
python -m venv venv
venv\Scripts\activate       # Windows
source venv/bin/activate    # macOS/Linux

pip install -r requirements.txt
python main.py
```

---

## Distress Mode — Safe Word

To exit Distress Mode, type the safe word on your keyboard:

> **"I am Iron Man"**

The screen will immediately unblack and the app will reappear.

---

## AI Chat

The AI Chat uses **Claude (claude-haiku-4-5)** via the Anthropic API. It maintains conversation context across turns and understands Boston-area safety information.

If offline, it falls back to built-in safety responses automatically. The green/orange dot in the chat header shows connection status.

---

## Emergency Services on Map

Click **"Show Nearby Services"** in the Navigate tab to display:
- 🏥 6 major hospitals (Brigham & Women's, MGH, BMC, etc.)
- 🚓 6 Boston Police stations + Simmons Campus Security
- 🚒 4 Fire stations
- ⛺ Emergency shelters

---

## Expanded Crime Data

35+ crime zones now cover:
- **Boston neighborhoods**: Roxbury, Dorchester, Tremont, South End, East Boston, Mattapan, Grove Hall, Allston
- **Greater Boston**: Somerville, Quincy, Cambridge
- **Massachusetts cities**: Worcester, Springfield, Brockton, Lynn, Lowell, Lawrence, New Bedford, Fall River, Holyoke

---

## Architecture

```
main.py          — Launcher: generates assets, starts GUI
gui.py           — PyQt5 UI (v3.0): all panels, dialogs, Distress Mode, Alarm
map_generator.py — Folium maps with crime overlays, emergency services, routes
routing_osrm.py  — Multi-provider routing (OSRM → Valhalla → Local fallback)
ai_monitor.py    — Background GPS anomaly detection
api.py           — Local Flask notification server
safety.py        — Crime score calculations
contacts.json    — Demo contact list
```

---

## Routing Chain

1. **OSRM** — real road data, fastest
2. **Valhalla** — OSM routing fallback
3. **GraphHopper** — alternative routing
4. **Overpass API** — OSM road network
5. **Local approximation** — always works offline

---

*Built for SharkHack 2026 @ Simmons University*
