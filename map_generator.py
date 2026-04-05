# map_generator.py  — Campus Safety v2.0
"""
Generates premium dark-themed Folium maps with:
  - Crime zone overlays (red/orange circles with labels)
  - Route rendering (shortest=red, safest=green)
  - Animated GPS dot along route
  - ETA panel
  - Clean legend
"""

import os, json, math
from pathlib import Path
from typing import List, Tuple, Optional, Dict
import folium

PROJECT_ROOT = Path(__file__).parent.resolve()
ASSETS_DIR   = PROJECT_ROOT / "assets"
ASSETS_DIR.mkdir(exist_ok=True)
DEFAULT_MAP  = ASSETS_DIR / "simmons_map.html"

SIMMONS_COORDS = (42.3401576, -71.1029040)

CRIME_ZONES = [
    {"lat": 42.3290, "lng": -71.0840, "r": 420, "label": "Roxbury",         "level": "high"},
    {"lat": 42.3320, "lng": -71.0780, "r": 360, "label": "Dudley Sq",        "level": "high"},
    {"lat": 42.3350, "lng": -71.0640, "r": 300, "label": "South End",        "level": "medium"},
    {"lat": 42.3620, "lng": -71.0600, "r": 280, "label": "Mass Ave",         "level": "medium"},
    {"lat": 42.3500, "lng": -71.0590, "r": 320, "label": "Back Bay Night",   "level": "medium"},
    {"lat": 42.3400, "lng": -71.0550, "r": 310, "label": "Tremont Corridor", "level": "high"},
    {"lat": 42.3640, "lng": -71.0200, "r": 260, "label": "East Boston",      "level": "medium"},
    {"lat": 42.3260, "lng": -71.1080, "r": 340, "label": "Jamaica Plain S.", "level": "medium"},
    {"lat": 42.3030, "lng": -71.0610, "r": 310, "label": "Dorchester Ave",   "level": "high"},
    {"lat": 42.3080, "lng": -71.0780, "r": 280, "label": "Bowdoin/Geneva",   "level": "high"},
    {"lat": 42.2960, "lng": -71.0600, "r": 260, "label": "Codman Sq",        "level": "medium"},
    {"lat": 42.3710, "lng": -71.0390, "r": 240, "label": "Maverick Sq",      "level": "medium"},
]

def _haversine(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p = math.pi / 180
    a = (math.sin((lat2-lat1)*p/2)**2 +
         math.cos(lat1*p)*math.cos(lat2*p)*math.sin((lon2-lon1)*p/2)**2)
    return 2 * R * math.asin(math.sqrt(max(0, min(1, a))))

def _path_len(coords):
    if len(coords) < 2:
        return 0
    return sum(_haversine(coords[i][0], coords[i][1],
                           coords[i+1][0], coords[i+1][1])
               for i in range(len(coords)-1))

def _format_eta(s):
    m = int(s/60)
    if m < 1: return "< 1 min"
    if m < 60: return f"{m} min"
    return f"{m//60}h {m%60:02d}min"

def generate_map(
    output_html: str = str(DEFAULT_MAP),
    origin: Optional[Tuple[float,float]] = None,
    destination: Optional[Tuple[float,float]] = None,
    show_routes: bool = False,
    route_geometries: Optional[Dict[str, List[Tuple[float,float]]]] = None,
    route_meta: Optional[Dict] = None,
) -> str:
    center = origin if origin else SIMMONS_COORDS

    m = folium.Map(
        location=center,
        zoom_start=14,
        control_scale=True,
        tiles="CartoDB dark_matter",
    )

    # ── Crime zones ────────────────────────────────────────────────────────────
    for z in CRIME_ZONES:
        color = "#ff3333" if z["level"] == "high" else "#ff8800"
        folium.Circle(
            location=(z["lat"], z["lng"]),
            radius=z["r"],
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.15,
            weight=1.5,
            tooltip=f"⚠ {z['label']} — {z['level'].upper()} crime area",
            popup=folium.Popup(
                f"<div style='font-family:sans-serif;background:#0d1a2a;color:#e0e8f0;"
                f"padding:8px;border-radius:8px;'>"
                f"<b style='color:{color}'>⚠ {z['label']}</b><br>"
                f"Risk level: <b style='color:{color}'>{z['level'].upper()}</b><br>"
                f"Radius: {z['r']} m</div>",
                max_width=220,
            ),
        ).add_to(m)
        folium.map.Marker(
            location=(z["lat"], z["lng"]),
            icon=folium.DivIcon(
                html=(
                    f"<div style='font-size:10px;color:{color};"
                    f"font-weight:bold;white-space:nowrap;"
                    f"text-shadow:0 0 4px #000,0 0 4px #000;'>"
                    f"⚠ {z['label']}</div>"
                ),
                icon_size=(130, 20),
                icon_anchor=(65, 0),
            ),
        ).add_to(m)

    # ── Origin marker (Simmons) ────────────────────────────────────────────────
    folium.Marker(
        location=SIMMONS_COORDS,
        popup=folium.Popup(
            "<div style='background:#0d1a2a;color:#7ec8e3;padding:8px;"
            "border-radius:8px;font-family:sans-serif;'>"
            "<b>🏫 Simmons University</b><br>Your starting point</div>",
            max_width=200,
        ),
        icon=folium.Icon(color="blue", icon="user", prefix="fa"),
    ).add_to(m)

    # ── Routes ─────────────────────────────────────────────────────────────────
    eta_html = ""

    if show_routes and origin and destination and route_geometries:
        shortest = route_geometries.get("shortest", [])
        safest   = route_geometries.get("safest",   [])
        meta     = route_meta or {}

        def _get(key, sub, fallback=0):
            v = meta.get(key, {})
            if isinstance(v, dict):
                return v.get(sub, fallback) or fallback
            return fallback

        if shortest and len(shortest) >= 2:
            folium.PolyLine(
                shortest, color="#e74c3c", weight=5, opacity=0.85,
                tooltip="🔴 Shortest route",
                dash_array="8,4",
            ).add_to(m)

        if safest and len(safest) >= 2:
            folium.PolyLine(
                safest, color="#2ecc71", weight=6, opacity=0.9,
                tooltip="🟢 Safest route (recommended)",
            ).add_to(m)

        # Destination marker
        folium.Marker(
            location=destination,
            popup=folium.Popup(
                "<div style='background:#0d1a2a;color:#e0e8f0;padding:8px;"
                "border-radius:8px;font-family:sans-serif;'>"
                "<b>📍 Destination</b></div>",
                max_width=150,
            ),
            icon=folium.Icon(color="red", icon="flag", prefix="fa"),
        ).add_to(m)

        # ETA panel
        active = safest if len(safest) >= 2 else shortest
        if active:
            dist_m  = _get("safest", "distance_m") or _path_len(active)
            dur_s   = _get("safest", "duration_s") or (dist_m / 1.4)
            dist_km = round(dist_m / 1000, 2)

            walk_s    = max(dur_s, dist_m / 1.4)
            bike_s    = dist_m / 4.2
            car_s     = dist_m / 10.0
            transit_s = walk_s * 0.5

            eta_html = f"""
<div id="eta-panel" style="
    position:fixed; bottom:30px; right:20px; z-index:9999;
    background:rgba(8,14,22,0.95); color:#d0e4f4;
    border-radius:16px; padding:18px 22px; min-width:230px;
    font-family:'Segoe UI',Arial,sans-serif; font-size:13px;
    box-shadow:0 6px 32px rgba(0,0,0,0.7);
    border:1px solid #1a3a54;
    backdrop-filter:blur(10px);
">
  <div style="font-weight:800;font-size:14px;margin-bottom:12px;color:#5ab4e0;letter-spacing:0.5px;">
    🗺&nbsp; Travel Options
  </div>
  <div style="margin-bottom:8px;padding:6px 10px;background:#0a1a28;border-radius:8px;
              font-size:11px;color:#3a7090;">
    Distance: <b style="color:#c0d8f0">{dist_km} km</b>
  </div>
  <table style="width:100%;border-collapse:collapse;">
    <tr style="border-bottom:1px solid #0f2030;">
      <td style="padding:6px 4px;color:#4a8ab0;">🚶 Walk</td>
      <td style="text-align:right;font-weight:700;color:#d0e8f8;">{_format_eta(walk_s)}</td>
    </tr>
    <tr style="border-bottom:1px solid #0f2030;">
      <td style="padding:6px 4px;color:#4a8ab0;">🚲 Bike</td>
      <td style="text-align:right;font-weight:700;color:#d0e8f8;">{_format_eta(bike_s)}</td>
    </tr>
    <tr style="border-bottom:1px solid #0f2030;">
      <td style="padding:6px 4px;color:#4a8ab0;">🚗 Drive</td>
      <td style="text-align:right;font-weight:700;color:#d0e8f8;">{_format_eta(car_s)}</td>
    </tr>
    <tr>
      <td style="padding:6px 4px;color:#4a8ab0;">🚌 Transit</td>
      <td style="text-align:right;font-weight:700;color:#d0e8f8;">{_format_eta(transit_s)}</td>
    </tr>
  </table>
  <div style="margin-top:12px;display:flex;gap:12px;font-size:10px;color:#2a5070;">
    <span>🟢 Safest path</span>
    <span>🔴 Shortest path</span>
  </div>
</div>"""

    # ── Save ───────────────────────────────────────────────────────────────────
    Path(output_html).parent.mkdir(parents=True, exist_ok=True)
    m.save(output_html)

    # ── Inject extras ──────────────────────────────────────────────────────────
    inject = eta_html

    # Animated GPS dot
    if show_routes and origin and destination and route_geometries:
        active = route_geometries.get("safest") or route_geometries.get("shortest") or []
        if active and len(active) >= 2:
            total_dist = _path_len(active) or 1.0
            cum = [0.0]
            s = 0.0
            for i in range(len(active)-1):
                s += _haversine(active[i][0], active[i][1],
                                 active[i+1][0], active[i+1][1])
                cum.append(s)
            anim_total = 16.0
            times_js = [round(c / total_dist * anim_total * 1000) for c in cum]
            coords_js = [[p[0], p[1]] for p in active]

            inject += f"""
<script>
(function(){{
  var coords={json.dumps(coords_js)};
  var times={json.dumps(times_js)};
  function getMap(){{
    for(var k in window){{
      try{{if(window[k]&&window[k]._layers&&typeof window[k].setView==='function')return window[k];}}catch(e){{}}
    }}
    return null;
  }}
  function init(){{
    var map=getMap();
    if(!map){{setTimeout(init,300);return;}}
    var dot=L.circleMarker(coords[0],{{
      radius:10,color:'#fff',fillColor:'#2b9af3',
      fillOpacity:1,weight:2.5
    }}).addTo(map).bindTooltip('📍 You',{{permanent:false}});
    var start=null;
    var total=times[times.length-1];
    function step(ts){{
      if(!start)start=ts;
      var elapsed=(ts-start)%(total+1500);
      if(elapsed>total){{dot.setLatLng(coords[coords.length-1]);requestAnimationFrame(step);return;}}
      var idx=0;
      for(var i=0;i<times.length-1;i++){{if(elapsed>=times[i]&&elapsed<=times[i+1]){{idx=i;break;}}}}
      var seg=times[Math.min(idx+1,times.length-1)]-times[idx];
      var frac=seg===0?0:(elapsed-times[idx])/seg;
      var c1=coords[idx];var c2=coords[Math.min(idx+1,coords.length-1)];
      dot.setLatLng([c1[0]+(c2[0]-c1[0])*frac,c1[1]+(c2[1]-c1[1])*frac]);
      requestAnimationFrame(step);
    }}
    requestAnimationFrame(step);
  }}
  setTimeout(init,800);
}})();
</script>"""

    # Legend
    inject += """
<div style="
    position:fixed; top:80px; left:14px; z-index:9999;
    background:rgba(8,14,22,0.93); color:#c0d8f4;
    border-radius:12px; padding:12px 16px; font-size:11px;
    font-family:'Segoe UI',Arial,sans-serif;
    box-shadow:0 4px 20px rgba(0,0,0,0.6);
    border:1px solid #1a3050;
    backdrop-filter:blur(8px);
">
  <div style="font-weight:800;margin-bottom:8px;color:#5ab4e0;font-size:12px;">🔍 Legend</div>
  <div style="margin:3px 0;"><span style="color:#ff3333">●</span> High crime zone</div>
  <div style="margin:3px 0;"><span style="color:#ff8800">●</span> Medium crime zone</div>
  <div style="margin:3px 0;color:#3a5070;">──────────</div>
  <div style="margin:3px 0;"><span style="color:#e74c3c">━━</span> Shortest route</div>
  <div style="margin:3px 0;"><span style="color:#2ecc71">━━</span> Safest route</div>
  <div style="margin:3px 0;color:#3a5070;">──────────</div>
  <div style="margin:3px 0;"><span style="color:#3d8fe0">●</span> Your location</div>
</div>"""

    if inject:
        with open(output_html, "r", encoding="utf-8") as f:
            html = f.read()
        html = html.replace("</body>", inject + "\n</body>")
        with open(output_html, "w", encoding="utf-8") as f:
            f.write(html)

    return str(output_html)


if __name__ == "__main__":
    generate_map()
    print("Done →", DEFAULT_MAP)
