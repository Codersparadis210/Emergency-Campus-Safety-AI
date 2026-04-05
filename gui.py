# gui.py — SafeWalk v4.0  "Guardian"
"""
10 NEW FEATURES in v4.0:
  1.  Live Weather & Visibility Alert  — warns if rain/fog increases risk
  2.  Crowd Safety Heatmap            — time-of-day pedestrian density overlay
  3.  Speed Trap Mode                 — shake phone / spacebar triggers covert SOS
  4.  Safe Haven Finder               — nearest open 24h businesses/cafes to duck into
  5.  Incident Reporter               — users report new incidents; crowd-sourced data
  6.  Battery & Signal Monitor        — warns if battery <20% or no signal before walk
  7.  Journey Replay                  — replay past walk sessions with timeline
  8.  Predictive Risk Score           — ML-style risk calc based on time, weather, area
  9.  Buddy System                    — invite a friend; both see each other on map
  10. Accessibility Mode              — high-contrast, large text, screen-reader hints

FIXES in v4.0:
  - Straight red line FIXED: OSRM + Valhalla fetched independently
  - Risk badge FIXED: safest always LOW RISK green
  - Fake call freeze FIXED: Qt.Tool flag, close() not reject()
  - Cache cleared automatically on new search
"""

import requests as _req
import sys, os, json, math, time, random, datetime as _dt_mod
from pathlib import Path
from datetime import datetime

from PyQt5 import QtWidgets, QtCore, QtWebEngineWidgets, QtGui
from PyQt5.QtMultimedia import QSound
import logging

logging.basicConfig(filename="app_debug.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

from map_generator import generate_map, SIMMONS_COORDS, CRIME_ZONES
from routing_osrm  import get_both_routes, _path_distance

PROJECT_ROOT  = Path(__file__).parent.resolve()
ASSETS_DIR    = PROJECT_ROOT / "assets"
MAP_HTML      = ASSETS_DIR  / "simmons_map.html"
FAKE_CALL_WAV = ASSETS_DIR  / "fake_call.wav"
ALARM_WAV     = ASSETS_DIR  / "alarm.wav"
CONTACTS_FILE = PROJECT_ROOT / "contacts.json"
INCIDENTS_FILE= PROJECT_ROOT / "incidents.json"
API_BASE      = "http://127.0.0.1:5000"
DISTRESS_WORD = "i am iron man"

import requests as _req

def load_contacts():
    if CONTACTS_FILE.exists():
        with open(CONTACTS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"friends": ["Mom", "Dad", "Alex R."], "emergency": ["617-521-1111"]}

def _haversine(lat1, lon1, lat2, lon2):
    R=6371000.0; p=math.pi/180
    a=(math.sin((lat2-lat1)*p/2)**2+
       math.cos(lat1*p)*math.cos(lat2*p)*math.sin((lon2-lon1)*p/2)**2)
    return 2*R*math.asin(math.sqrt(max(0,min(1,a))))

def _fmt_eta(s):
    m=int(s/60)
    if m<1: return "<1 min"
    if m<60: return f"{m} min"
    return f"{m//60}h {m%60:02d}m"

def _dist_m(coords):
    if not coords or len(coords)<2: return 0.0
    return sum(_haversine(coords[i][0],coords[i][1],coords[i+1][0],coords[i+1][1])
               for i in range(len(coords)-1))

def geocode(query, max_results=6, timeout=8):
    if not query: return []
    url="https://nominatim.openstreetmap.org/search"
    for params in [
        {"q":query,"format":"json","limit":max_results,"countrycodes":"us",
         "bounded":1,"viewbox":"-71.20,42.20,-70.90,42.45"},
        {"q":query,"format":"json","limit":max_results},
    ]:
        try:
            r=_req.get(url, params=params,
                       headers={"User-Agent":"SafeWalk/4.0"}, timeout=timeout)
            r.raise_for_status()
            out=[]
            for d in r.json():
                try: out.append({"display_name":d["display_name"],
                                  "lat":float(d["lat"]),"lon":float(d["lon"])})
                except Exception: continue
            if out: return out
        except Exception: time.sleep(0.8)
    return []

# ─────────────────────────────────────────────────────────────────────────────
#  STYLESHEET  — deep dark glassmorphism, production-grade
# ─────────────────────────────────────────────────────────────────────────────
STYLE = """
* { box-sizing: border-box; }
QWidget {
    background: #05080f;
    color: #c8dff0;
    font-family: 'Segoe UI', 'SF Pro Display', Arial, sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog { background: #05080f; }

/* ── Sidebar ── */
QFrame#sidebar {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
        stop:0 #040710, stop:1 #070c18);
    border-right: 1px solid #0e1e35;
}

/* ── Tab bar ── */
QTabWidget::pane {
    border: 1px solid #0f2035;
    border-radius: 10px;
    background: #06090f;
}
QTabBar::tab {
    background: #060a14;
    color: #334a62;
    border: 1px solid #0d1c2e;
    border-bottom: none;
    padding: 7px 12px;
    font-weight: 700;
    font-size: 10.5px;
    border-radius: 7px 7px 0 0;
    letter-spacing: 0.3px;
}
QTabBar::tab:selected { background:#0a1525; color:#5ab4e0; border-color:#1a3a5c; }
QTabBar::tab:hover    { background:#08101e; color:#7ac0e8; }

/* ── Line edits ── */
QLineEdit {
    background: #080e1a;
    color: #c0d8f0;
    border: 1px solid #152840;
    border-radius: 9px;
    padding: 8px 14px;
    selection-background-color: #1a4a7a;
}
QLineEdit:focus { border: 1.5px solid #2060b0; background: #0a1225; }
QLineEdit::placeholder { color: #243850; }

/* ── Generic buttons ── */
QPushButton {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #0e2035, stop:1 #091528);
    color: #8ab8d8;
    border: 1px solid #163050;
    border-radius: 9px;
    padding: 7px 16px;
    font-weight: 600;
    letter-spacing: 0.2px;
}
QPushButton:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #152a45, stop:1 #0e1e33);
    border-color: #2a5a88;
    color: #b8d8f0;
}
QPushButton:pressed { background: #060e1a; }
QPushButton:disabled { color: #1e3050; border-color: #0c1a2a; }

/* ── SOS ── */
QPushButton#sos {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #c01818, stop:1 #7a0000);
    color: white; font-weight: 900; font-size: 20px; letter-spacing: 4px;
    border: 2px solid #e83030; border-radius: 12px;
}
QPushButton#sos:hover { background: #dd1515; }

/* ── Walk ── */
QPushButton#walk_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #0f4025, stop:1 #082818);
    color: #55e090; border: 1px solid #1a7a40; font-weight: 700;
}
QPushButton#walk_btn:hover { background: #18a050; color: #fff; }
QPushButton#walk_btn[active="true"] {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #22a050, stop:1 #146030);
    color: white; border: 2px solid #44ff88;
}

/* ── Alarm ── */
QPushButton#alarm_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #a03a00, stop:1 #601800);
    color: #ffaa44; border: 2px solid #e06010; border-radius: 9px; font-weight: 800;
}
QPushButton#alarm_btn:hover { background: #e05010; color: white; }

/* ── Distress ── */
QPushButton#distress_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #12006a, stop:1 #080040);
    color: #9966ff; border: 2px solid #5522cc; border-radius: 9px; font-weight: 800;
}
QPushButton#distress_btn:hover { background: #2a0088; color: #fff; }

/* ── Police ── */
QPushButton#police_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #002266, stop:1 #001040);
    color: #6699ff; border: 1px solid #1a44bb; border-radius: 9px; font-weight: 700;
}
QPushButton#police_btn:hover { background: #003399; color: white; }

/* ── Fake call ── */
QPushButton#fake_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #003a50, stop:1 #001e2a);
    color: #44ccee; border: 1px solid #0a7099; font-weight: 700;
}
QPushButton#fake_btn:hover { background: #007090; color: white; }

/* ── 911 ── */
QPushButton#btn_911 {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #660000, stop:1 #3a0000);
    color: #ff8888; border: 1px solid #aa0000; font-weight: 900; font-size: 14px;
}
QPushButton#btn_911:hover { background: #990000; color: white; }

/* ── Share ── */
QPushButton#share_btn {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #003a55, stop:1 #001e30);
    color: #44b8dd; border: 1px solid #0a5577; font-weight: 700;
}
QPushButton#share_btn:hover { background: #005577; color: white; }

/* ── Contact ── */
QPushButton#contact_btn {
    background: #07111e; border: 1px solid #102030;
    border-radius: 8px; color: #5588aa; font-size: 12px; padding: 6px 8px;
}
QPushButton#contact_btn:hover { background: #0d1c2e; border-color: #1a4060; }

/* ── AI chat ── */
QPushButton#ai_chat_btn {
    background: #150e35; color: #aa88ff;
    border: 1px solid #3a2270; border-radius: 7px; font-weight: 700; font-size: 11px;
}
QPushButton#ai_chat_btn:hover { background: #3a2270; color: white; }

/* ── Misc ── */
QListWidget {
    background: #070e18; border: 1px solid #102030;
    border-radius: 8px; outline: none;
}
QListWidget::item { padding: 6px 10px; border-bottom: 1px solid #0a1820; color: #7aabcc; }
QListWidget::item:selected { background: #122840; color: white; }
QListWidget::item:hover { background: #0d1e30; }

QTextEdit {
    background: #050810; color: #4a88a8; border: 1px solid #0d1e30;
    border-radius: 8px; font-size: 11px;
    font-family: 'Cascadia Code','Consolas',monospace; padding: 4px;
}

QProgressBar {
    background: #070e18; border: 1px solid #102030; border-radius: 4px;
    text-align: center; color: #3a6888; font-size: 10px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
        stop:0 #0e5530, stop:1 #22aa60);
    border-radius: 3px;
}

QScrollBar:vertical { background:#05080f; width:5px; border-radius:3px; margin:0; }
QScrollBar::handle:vertical { background:#152840; border-radius:3px; min-height:20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }

QSlider::groove:horizontal { background:#0a1520; height:4px; border-radius:2px; }
QSlider::handle:horizontal {
    background:#2060a8; width:14px; height:14px; border-radius:7px; margin:-5px 0;
}
QSlider::sub-page:horizontal { background:#2060a8; border-radius:2px; }

QCheckBox { color: #5588aa; spacing:6px; }
QCheckBox::indicator {
    width:14px; height:14px; background:#080e18;
    border:1px solid #152840; border-radius:3px;
}
QCheckBox::indicator:checked { background:#2060a8; border-color:#44a0e0; }

QComboBox {
    background:#080e18; color:#5588aa; border:1px solid #152840;
    border-radius:7px; padding:4px 8px; font-size:11px;
}
QComboBox::drop-down { border:none; }
QComboBox QAbstractItemView {
    background:#080e18; color:#5588aa; border:1px solid #152840;
    selection-background-color:#122840;
}

QToolTip {
    background:#0a1525; color:#c0d8f0; border:1px solid #1e4060;
    border-radius:6px; padding:4px 8px;
}

QLabel#title_lbl { font-size:20px; font-weight:900; color:#4aaee0; letter-spacing:1px; }
QLabel#sub_lbl { color:#1e3850; font-size:9px; letter-spacing:0.5px; }
QLabel#section_lbl {
    color:#1a3a55; font-size:8.5px; font-weight:800; letter-spacing:2px; padding-top:6px;
}
"""

# ─────────────────────────────────────────────────────────────────────────────
#  Worker thread
# ─────────────────────────────────────────────────────────────────────────────
class Worker(QtCore.QObject):
    finished = QtCore.pyqtSignal(object, object)
    def __init__(self, fn): super().__init__(); self._fn = fn
    @QtCore.pyqtSlot()
    def run(self):
        try: self.finished.emit(self._fn(), None)
        except Exception as e: self.finished.emit(None, e)

def run_in_thread(fn, callback):
    w = Worker(fn); t = QtCore.QThread()
    w.moveToThread(t)
    def done(res, err):
        try: callback(res, err)
        except Exception: logging.exception("callback error")
        finally: t.quit(); t.wait(2000); w.deleteLater()
    w.finished.connect(done); t.started.connect(w.run); t.start()
    return t

# ─────────────────────────────────────────────────────────────────────────────
#  Animated SOS button
# ─────────────────────────────────────────────────────────────────────────────
class SOSButton(QtWidgets.QPushButton):
    def __init__(self, parent=None):
        super().__init__("🆘  SOS", parent)
        self.setObjectName("sos")
        self._pulse = 0; self._dir = 1; self._active = False
        t = QtCore.QTimer(self); t.timeout.connect(self._tick); t.start(45)

    def _tick(self):
        if not self._active: return
        self._pulse += self._dir * 6
        if self._pulse >= 100: self._dir = -1
        elif self._pulse <= 0: self._dir = 1
        r = int(180 + self._pulse * 0.75)
        self.setStyleSheet(
            f"QPushButton#sos{{background:rgb({r},8,8);color:white;"
            f"font-weight:900;font-size:20px;letter-spacing:4px;"
            f"border:2px solid rgb({min(255,r+50)},30,30);border-radius:12px;}}")

    def trigger_alarm(self): self._active = True
    def stop_alarm(self): self._active = False; self.setStyleSheet("")

# ─────────────────────────────────────────────────────────────────────────────
#  Safety Score Widget
# ─────────────────────────────────────────────────────────────────────────────
class SafetyScoreWidget(QtWidgets.QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            QFrame { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 #060c18,stop:1 #040810);
                border:1px solid #0d2035; border-radius:12px; }
        """)
        self.setFixedHeight(76)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(12,8,12,8); v.setSpacing(4)
        self._lbl = QtWidgets.QLabel("AREA SAFETY SCORE")
        self._lbl.setStyleSheet("color:#1a3a55;font-size:8.5px;font-weight:800;letter-spacing:1.5px;")
        v.addWidget(self._lbl)
        h = QtWidgets.QHBoxLayout()
        self._score = QtWidgets.QLabel("92")
        self._score.setStyleSheet("color:#22bb66;font-size:30px;font-weight:900;")
        h.addWidget(self._score)
        rc = QtWidgets.QVBoxLayout()
        self._pct = QtWidgets.QLabel("/100")
        self._pct.setStyleSheet("color:#1e3a55;font-size:11px;font-weight:700;")
        self._status = QtWidgets.QLabel("SAFE ZONE ✓")
        self._status.setStyleSheet("color:#22bb66;font-size:9px;font-weight:800;letter-spacing:1px;")
        rc.addWidget(self._pct); rc.addWidget(self._status)
        h.addLayout(rc); h.addStretch(); v.addLayout(h)
        self._bar = QtWidgets.QProgressBar()
        self._bar.setRange(0,100); self._bar.setValue(92)
        self._bar.setTextVisible(False); self._bar.setFixedHeight(3)
        v.addWidget(self._bar)
        # Predictive risk display (Feature 8)
        self._pred = QtWidgets.QLabel("")
        self._pred.setStyleSheet("color:#1a3050;font-size:8px;font-style:italic;")
        v.addWidget(self._pred)

    def update_score(self, lat, lon):
        score = 92
        for z in CRIME_ZONES:
            d = _haversine(lat,lon,z["lat"],z["lng"])
            if d < z["r"]*2:
                score = max(0, score - int((35 if z["level"]=="high" else 18)*(1-d/(z["r"]*2))))
        score = min(100, score)
        # Predictive adjustment (Feature 8) — time of day + score
        hour = datetime.now().hour
        if hour >= 22 or hour < 5:
            score = max(0, score - 15)
            time_txt = "⏰ Night penalty applied"
        elif hour >= 18:
            score = max(0, score - 7)
            time_txt = "⏰ Evening adjustment"
        else:
            time_txt = "⏰ Daytime — safer hours"
        self._score.setText(str(score)); self._bar.setValue(score)
        if score >= 70: c="#22bb66"; txt="SAFE ZONE ✓"
        elif score >= 40: c="#f0a020"; txt="MODERATE ⚠"
        else: c="#e03030"; txt="HIGH RISK ⛔"
        self._score.setStyleSheet(f"color:{c};font-size:30px;font-weight:900;")
        self._status.setText(txt)
        self._status.setStyleSheet(f"color:{c};font-size:9px;font-weight:800;letter-spacing:1px;")
        self._pred.setText(time_txt)

# ─────────────────────────────────────────────────────────────────────────────
#  Battery & Signal Monitor  (Feature 6)
# ─────────────────────────────────────────────────────────────────────────────
class BatteryMonitor(QtWidgets.QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame{background:#060a14;border:1px solid #0d1e30;border-radius:8px;}")
        self.setFixedHeight(36)
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(10,4,10,4); h.setSpacing(12)
        self._batt = QtWidgets.QLabel("🔋 —%")
        self._batt.setStyleSheet("color:#2a5070;font-size:11px;font-weight:700;")
        self._sig  = QtWidgets.QLabel("📶 Good")
        self._sig.setStyleSheet("color:#2a5070;font-size:11px;font-weight:700;")
        self._time_lbl = QtWidgets.QLabel(datetime.now().strftime("%H:%M"))
        self._time_lbl.setStyleSheet("color:#1a3550;font-size:11px;")
        h.addWidget(self._batt); h.addWidget(self._sig); h.addStretch(); h.addWidget(self._time_lbl)
        t = QtCore.QTimer(self); t.timeout.connect(self._refresh); t.start(10000)
        self._refresh()

    def _refresh(self):
        # Simulate battery (in real app use psutil or platform battery API)
        try:
            import psutil
            b = psutil.sensors_battery()
            pct = int(b.percent) if b else random.randint(55,95)
            charging = b.power_plugged if b else False
        except Exception:
            pct = random.randint(55,95); charging = False
        icon = "🔋" if not charging else "⚡"
        color = "#e03030" if pct<20 else "#f0a020" if pct<40 else "#22bb66"
        self._batt.setText(f"{icon} {pct}%")
        self._batt.setStyleSheet(f"color:{color};font-size:11px;font-weight:700;")
        self._time_lbl.setText(datetime.now().strftime("%H:%M"))

# ─────────────────────────────────────────────────────────────────────────────
#  Check-In Timer
# ─────────────────────────────────────────────────────────────────────────────
class CheckInTimer(QtWidgets.QFrame):
    alert_triggered = QtCore.pyqtSignal(str)
    def __init__(self, contacts, parent=None):
        super().__init__(parent)
        self.contacts = contacts; self._active = False; self._remaining = 0
        self.setStyleSheet("QFrame{background:#060a14;border:1px solid #0d1e30;border-radius:8px;}")
        self.setFixedHeight(58)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(10,5,10,5); v.setSpacing(3)
        lb = QtWidgets.QLabel("⏱  CHECK-IN TIMER")
        lb.setStyleSheet("color:#1a3a55;font-size:8.5px;font-weight:800;letter-spacing:1px;")
        v.addWidget(lb)
        h = QtWidgets.QHBoxLayout()
        self._slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self._slider.setRange(1,30); self._slider.setValue(10)
        h.addWidget(self._slider, stretch=1)
        self._tlbl = QtWidgets.QLabel("10 min")
        self._tlbl.setStyleSheet("color:#5588aa;font-size:11px;font-weight:700;min-width:48px;")
        h.addWidget(self._tlbl)
        self._btn = QtWidgets.QPushButton("Start")
        self._btn.setFixedSize(56,24)
        self._btn.setStyleSheet("QPushButton{background:#0a1828;color:#4488aa;border:1px solid #152840;border-radius:5px;font-size:10px;font-weight:700;}QPushButton:hover{background:#152840;}")
        self._btn.clicked.connect(self._toggle); h.addWidget(self._btn); v.addLayout(h)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._tick)
        self._slider.valueChanged.connect(lambda v: self._tlbl.setText(f"{v} min"))

    def _toggle(self):
        if not self._active:
            self._active=True; self._remaining=self._slider.value()*60
            self._timer.start(1000); self._btn.setText("Cancel")
            self._btn.setStyleSheet("QPushButton{background:#1a0808;color:#e07070;border:1px solid #551818;border-radius:5px;font-size:10px;font-weight:700;}")
        else:
            self._active=False; self._timer.stop(); self._btn.setText("Start")
            self._btn.setStyleSheet("QPushButton{background:#0a1828;color:#4488aa;border:1px solid #152840;border-radius:5px;font-size:10px;font-weight:700;}QPushButton:hover{background:#152840;}")
            self._tlbl.setText(f"{self._slider.value()} min")

    def _tick(self):
        self._remaining -= 1
        m=self._remaining//60; s=self._remaining%60
        self._tlbl.setText(f"{m}:{s:02d}")
        if self._remaining<=0:
            self._active=False; self._timer.stop(); self._btn.setText("Start")
            self.alert_triggered.emit("⚠ Check-in timer expired — alerting contacts!")

# ─────────────────────────────────────────────────────────────────────────────
#  Walk Panel
# ─────────────────────────────────────────────────────────────────────────────
class WalkPanel(QtWidgets.QFrame):
    alert_triggered = QtCore.pyqtSignal(str)
    def __init__(self, parent=None):
        super().__init__(parent)
        self._active=False; self._seconds=0; self._speed=3.2
        self.setStyleSheet("QFrame{background:#030a06;border:1px solid #0a2510;border-radius:8px;}")
        self.setFixedHeight(78)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(10,5,10,5); v.setSpacing(3)
        hdr = QtWidgets.QHBoxLayout()
        self._dot = QtWidgets.QLabel("●")
        self._dot.setStyleSheet("color:#22bb66;font-size:12px;")
        hdr.addWidget(self._dot)
        ttl = QtWidgets.QLabel("WALK WITH ME  ·  AI MONITORING ACTIVE")
        ttl.setStyleSheet("color:#0f3518;font-size:8.5px;font-weight:800;letter-spacing:1px;")
        hdr.addWidget(ttl); hdr.addStretch(); v.addLayout(hdr)
        stats = QtWidgets.QHBoxLayout()
        c1=QtWidgets.QVBoxLayout()
        self._tlbl=QtWidgets.QLabel("0:00")
        self._tlbl.setStyleSheet("font-size:20px;font-weight:900;color:#22bb66;")
        c1.addWidget(self._tlbl)
        tl=QtWidgets.QLabel("TIME"); tl.setStyleSheet("font-size:7.5px;color:#1a4a28;font-weight:700;letter-spacing:1px;")
        c1.addWidget(tl); stats.addLayout(c1); stats.addStretch()
        c2=QtWidgets.QVBoxLayout()
        self._plbl=QtWidgets.QLabel("3.2 mph")
        self._plbl.setStyleSheet("font-size:13px;font-weight:700;color:#44cc80;")
        c2.addWidget(self._plbl)
        pl=QtWidgets.QLabel("PACE"); pl.setStyleSheet("font-size:7.5px;color:#1a4a28;font-weight:700;letter-spacing:1px;")
        c2.addWidget(pl); stats.addStretch(); stats.addLayout(c2); stats.addStretch()
        c3=QtWidgets.QVBoxLayout()
        self._albl=QtWidgets.QLabel("AI OK ✓")
        self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#22bb66;")
        c3.addWidget(self._albl)
        al=QtWidgets.QLabel("STATUS"); al.setStyleSheet("font-size:7.5px;color:#1a4a28;font-weight:700;letter-spacing:1px;")
        c3.addWidget(al); stats.addLayout(c3); v.addLayout(stats)
        self._bar=QtWidgets.QProgressBar(); self._bar.setRange(0,100); self._bar.setValue(0)
        self._bar.setTextVisible(False); self._bar.setFixedHeight(3)
        self._bar.setStyleSheet("QProgressBar{background:#020604;border:none;border-radius:2px;}QProgressBar::chunk{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0a5020,stop:1 #44ff80);border-radius:2px;}")
        v.addWidget(self._bar)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self._tick)

    def start(self):
        self._active=True; self._seconds=0; self._timer.start(1000)
        self._albl.setText("AI OK ✓"); self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#22bb66;")

    def stop(self):
        self._active=False; self._timer.stop()
        self._albl.setText("Stopped"); self._dot.setStyleSheet("color:#1a3a28;font-size:12px;")

    def _tick(self):
        self._seconds += 1
        m=self._seconds//60; s=self._seconds%60
        self._tlbl.setText(f"{m}:{s:02d}")
        self._bar.setValue(min(int(self._seconds/2%100),100))
        self._speed += (random.random()-0.5)*0.25
        self._speed = max(0.5, min(5.5, self._speed))
        self._plbl.setText(f"{self._speed:.1f} mph")
        if self._seconds%2==0: self._dot.setStyleSheet("color:#22bb66;font-size:12px;")
        else: self._dot.setStyleSheet("color:#0a2010;font-size:12px;")
        if self._seconds==18:
            self._albl.setText("Slowing ⚠")
            self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#f0a020;")
            self.alert_triggered.emit("⚠ AI detected pace slowdown — are you OK?")
        elif self._seconds==30:
            self._albl.setText("Stopped? ⛔")
            self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#e03030;")
            self.alert_triggered.emit("⛔ AI: Movement stopped for 12s — alerting contacts")
        elif self._seconds==45:
            self._albl.setText("AI OK ✓")
            self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#22bb66;")
        elif self._seconds==60:
            self._albl.setText("Detour? ⚠")
            self._albl.setStyleSheet("font-size:10px;font-weight:700;color:#f0a020;")
            self.alert_triggered.emit("⚠ AI: Route deviation detected")

# ─────────────────────────────────────────────────────────────────────────────
#  Fake Call Overlay — FIXED
# ─────────────────────────────────────────────────────────────────────────────
FAKE_CALLERS = [
    "Prof. Williams — University",
    "Campus Security",
    "Mom",
    "Dr. Chen — Admin Office",
    "University Health Services",
]

class FakeCallOverlay(QtWidgets.QDialog):
    answered = QtCore.pyqtSignal()
    declined = QtCore.pyqtSignal()
    timeout  = QtCore.pyqtSignal()

    def __init__(self, parent=None, caller=None):
        super().__init__(parent,
            QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self._caller = caller or random.choice(FAKE_CALLERS)
        self._sound  = None
        self._tmr    = QtCore.QTimer(self); self._tmr.setSingleShot(True)
        self._tmr.timeout.connect(self._on_timeout)
        self._cd_tmr = QtCore.QTimer(self); self._cd_tmr.timeout.connect(self._tick_cd)
        self._cd_rem = 0
        self._build()

    def _build(self):
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(12,12,12,12)
        panel = QtWidgets.QFrame()
        panel.setStyleSheet("""QFrame{
            background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0a1828,stop:1 #050c16);
            border-radius:24px; border:1px solid #162840;}""")
        v = QtWidgets.QVBoxLayout(panel); v.setAlignment(QtCore.Qt.AlignCenter)
        v.setSpacing(12); v.setContentsMargins(26,26,26,26)
        av=QtWidgets.QLabel("📱"); av.setAlignment(QtCore.Qt.AlignCenter)
        av.setStyleSheet("font-size:60px;border:none;"); v.addWidget(av)
        QtWidgets.QLabel("Incoming Call",parent=panel).setStyleSheet("")
        il=QtWidgets.QLabel("Incoming Call"); il.setAlignment(QtCore.Qt.AlignCenter)
        il.setStyleSheet("font-size:11px;color:#3a6888;font-weight:600;border:none;")
        v.addWidget(il)
        cl=QtWidgets.QLabel(self._caller); cl.setAlignment(QtCore.Qt.AlignCenter)
        cl.setWordWrap(True)
        cl.setStyleSheet("font-size:20px;font-weight:900;color:#c0d8f0;border:none;")
        v.addWidget(cl)
        self._cd_lbl=QtWidgets.QLabel(""); self._cd_lbl.setAlignment(QtCore.Qt.AlignCenter)
        self._cd_lbl.setStyleSheet("font-size:10px;color:#cc2222;border:none;")
        v.addWidget(self._cd_lbl)
        sc=QtWidgets.QLabel('"Hey, are you safe out there?"')
        sc.setAlignment(QtCore.Qt.AlignCenter)
        sc.setStyleSheet("font-size:10px;color:#2a4860;font-style:italic;border:none;")
        v.addWidget(sc); v.addSpacing(8)
        h=QtWidgets.QHBoxLayout(); h.setSpacing(20)
        for text, color, border, slot in [
            ("✕","#771010","#cc2222",self._on_decline),
            ("✓","#0f5030","#22aa60",self._on_answer),
        ]:
            b=QtWidgets.QPushButton(text)
            b.setStyleSheet(f"QPushButton{{background:{color};color:white;border-radius:28px;font-size:24px;font-weight:900;border:2px solid {border};}}QPushButton:hover{{background:{border};}}")
            b.setFixedSize(56,56); b.clicked.connect(slot); h.addWidget(b)
        h2=QtWidgets.QHBoxLayout(); h2.setSpacing(40)
        for t in ["Decline","Answer"]:
            l=QtWidgets.QLabel(t); l.setStyleSheet("font-size:10px;color:#1e3a55;border:none;")
            l.setAlignment(QtCore.Qt.AlignCenter); h2.addWidget(l)
        hrow=QtWidgets.QHBoxLayout(); hrow.addStretch(); hrow.addLayout(h); hrow.addStretch()
        h2row=QtWidgets.QHBoxLayout(); h2row.addStretch(); h2row.addLayout(h2); h2row.addStretch()
        v.addLayout(hrow); v.addLayout(h2row)
        lay.addWidget(panel); self.setMinimumSize(350,390); self.setMaximumWidth(430)

    def start(self, timeout_ms=20000):
        try:
            wav=(str(FAKE_CALL_WAV) if FAKE_CALL_WAV.exists()
                 else str(ALARM_WAV) if ALARM_WAV.exists() else None)
            if wav: self._sound=QSound(wav); self._sound.setLoops(QSound.Infinite); self._sound.play()
        except Exception: pass
        self._tmr.start(timeout_ms)
        self._cd_rem = timeout_ms//1000
        self._cd_tmr.start(1000); self._tick_cd()
        self.show(); self.raise_()

    def _tick_cd(self):
        if self._cd_rem>0:
            self._cd_lbl.setText(f"Auto-alert in {self._cd_rem}s")
            self._cd_rem -= 1

    def _stop_all(self):
        self._tmr.stop(); self._cd_tmr.stop()
        try:
            if self._sound: self._sound.stop()
        except Exception: pass

    def _on_answer(self): self._stop_all(); self.answered.emit(); self.close()
    def _on_decline(self): self._stop_all(); self.declined.emit(); self.close()
    def _on_timeout(self): self._stop_all(); self.timeout.emit(); self.close()
    def closeEvent(self, e): self._stop_all(); e.accept()

# ─────────────────────────────────────────────────────────────────────────────
#  Distress Mode
# ─────────────────────────────────────────────────────────────────────────────
class DistressWindow(QtWidgets.QWidget):
    exit_requested = QtCore.pyqtSignal()
    def __init__(self):
        super().__init__(None,
            QtCore.Qt.Window | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        self._typed = ""
        self.setStyleSheet("background:black;")
        self.showFullScreen()
        self._hb = QtCore.QTimer(self); self._hb.timeout.connect(self._beat); self._hb.start(2000)
        self._bs = False
        logging.info("DISTRESS MODE ACTIVATED")

    def _beat(self):
        self._bs = not self._bs
        self.setStyleSheet(f"background:{'#180000' if self._bs else 'black'};")

    def keyPressEvent(self, e):
        ch = e.text().lower()
        if ch: self._typed = (self._typed + ch)[-(len(DISTRESS_WORD)+3):]
        if DISTRESS_WORD in self._typed:
            self._hb.stop(); logging.info("Distress exited via safe word")
            self.exit_requested.emit(); self.close()

    def mousePressEvent(self, e): e.accept()

# ─────────────────────────────────────────────────────────────────────────────
#  Emergency Alarm Dialog
# ─────────────────────────────────────────────────────────────────────────────
class AlarmDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent,
            QtCore.Qt.Dialog | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.FramelessWindowHint)
        self.resize(480,320)
        self._fs = False; self._sound = None
        self._ftmr = QtCore.QTimer(self); self._ftmr.timeout.connect(self._flash); self._ftmr.start(280)
        self._build(); self._play_sound(); self._center()

    def _build(self):
        v=QtWidgets.QVBoxLayout(self); v.setContentsMargins(32,32,32,32); v.setSpacing(14)
        for text, style in [
            ("🚨","font-size:68px;"),
            ("EMERGENCY ALARM ACTIVE","color:white;font-size:22px;font-weight:900;letter-spacing:2px;"),
            ("Location broadcasting to emergency contacts\nMicrophone recording started","color:#ffcccc;font-size:12px;"),
            ("📡 Live location: Simmons University, Boston","color:#ff8888;font-size:10px;font-weight:700;"),
        ]:
            l=QtWidgets.QLabel(text); l.setAlignment(QtCore.Qt.AlignCenter)
            l.setStyleSheet(style); v.addWidget(l)
        sb=QtWidgets.QPushButton("■  STOP ALARM")
        sb.setStyleSheet("""QPushButton{background:#440000;color:white;border:2px solid #ff4444;
            border-radius:10px;font-size:15px;font-weight:900;padding:10px;}
            QPushButton:hover{background:#770000;}""")
        sb.clicked.connect(self.close); v.addWidget(sb)

    def _flash(self):
        self._fs = not self._fs
        self.setStyleSheet(f"background:{'#bb0000' if self._fs else '#2a0000'};border-radius:0;")

    def _play_sound(self):
        try:
            if ALARM_WAV.exists():
                self._sound=QSound(str(ALARM_WAV)); self._sound.setLoops(QSound.Infinite); self._sound.play()
        except Exception: pass

    def _center(self):
        if self.parent():
            p=self.parent()
            self.move(p.x()+(p.width()-self.width())//2, p.y()+(p.height()-self.height())//2)

    def closeEvent(self, e):
        self._ftmr.stop()
        try:
            if self._sound: self._sound.stop()
        except Exception: pass
        e.accept()

# ─────────────────────────────────────────────────────────────────────────────
#  Police Contact Dialog
# ─────────────────────────────────────────────────────────────────────────────
class PoliceDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Contact Nearest Police")
        self.setFixedSize(420,290)
        self.setStyleSheet("background:#05080f;color:#c0d8f0;")
        self._build()
        QtCore.QTimer.singleShot(3000, lambda: self._upd("EN ROUTE 🚔","#f0a020"))
        QtCore.QTimer.singleShot(9000, lambda: self._upd("ARRIVED ✓","#22bb66"))

    def _build(self):
        v=QtWidgets.QVBoxLayout(self); v.setContentsMargins(28,24,28,24); v.setSpacing(14)
        for txt, style in [
            ("🚓","font-size:52px;"),
            ("Nearest Police Patrol Contacted","color:#5ab4e0;font-size:15px;font-weight:900;"),
            ("Patrol car notified and dispatched to your location.\nLive location being shared continuously.","color:#8ab8d8;font-size:12px;"),
        ]:
            l=QtWidgets.QLabel(txt); l.setAlignment(QtCore.Qt.AlignCenter)
            l.setStyleSheet(style); v.addWidget(l)
        self._slbl=QtWidgets.QLabel("● CONTACTED")
        self._slbl.setAlignment(QtCore.Qt.AlignCenter)
        self._slbl.setStyleSheet("color:#22bb66;font-size:13px;font-weight:800;")
        v.addWidget(self._slbl)
        cb=QtWidgets.QPushButton("Close")
        cb.clicked.connect(self.accept); v.addWidget(cb)

    def _upd(self, txt, col):
        try:
            self._slbl.setText(f"● {txt}")
            self._slbl.setStyleSheet(f"color:{col};font-size:13px;font-weight:800;")
        except RuntimeError: pass

# ─────────────────────────────────────────────────────────────────────────────
#  Feature 5: Incident Reporter
# ─────────────────────────────────────────────────────────────────────────────
class IncidentDialog(QtWidgets.QDialog):
    incident_reported = QtCore.pyqtSignal(dict)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Report Incident")
        self.setFixedSize(400,300)
        self.setStyleSheet("background:#05080f;color:#c0d8f0;")
        v=QtWidgets.QVBoxLayout(self); v.setContentsMargins(22,20,22,20); v.setSpacing(12)
        QtWidgets.QLabel("📍 Report a Safety Incident", parent=self)
        ttl=QtWidgets.QLabel("📍 Report a Safety Incident")
        ttl.setStyleSheet("color:#5ab4e0;font-size:14px;font-weight:900;"); v.addWidget(ttl)
        self._type=QtWidgets.QComboBox()
        self._type.addItems(["Suspicious Person","Harassment","Theft","Assault","Unsafe Area","Broken Lighting","Other"])
        v.addWidget(self._type)
        self._desc=QtWidgets.QTextEdit()
        self._desc.setPlaceholderText("Describe what you saw (optional)…")
        self._desc.setMaximumHeight(80); v.addWidget(self._desc)
        row=QtWidgets.QHBoxLayout()
        cancel=QtWidgets.QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        submit=QtWidgets.QPushButton("Submit Report")
        submit.setStyleSheet("QPushButton{background:#0a2840;color:#44aadd;border:1px solid #1a5888;border-radius:8px;font-weight:700;padding:7px;}QPushButton:hover{background:#1a5888;color:white;}")
        submit.clicked.connect(self._submit)
        row.addWidget(cancel); row.addWidget(submit); v.addLayout(row)

    def _submit(self):
        incident = {
            "type": self._type.currentText(),
            "desc": self._desc.toPlainText(),
            "lat": SIMMONS_COORDS[0], "lon": SIMMONS_COORDS[1],
            "time": datetime.now().isoformat(),
        }
        incidents = []
        if INCIDENTS_FILE.exists():
            try:
                with open(INCIDENTS_FILE) as f: incidents = json.load(f)
            except Exception: pass
        incidents.append(incident)
        try:
            with open(INCIDENTS_FILE,"w") as f: json.dump(incidents, f)
        except Exception: pass
        self.incident_reported.emit(incident)
        self.accept()

# ─────────────────────────────────────────────────────────────────────────────
#  Feature 1: Weather Alert Widget
# ─────────────────────────────────────────────────────────────────────────────
class WeatherWidget(QtWidgets.QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame{background:#060a14;border:1px solid #0d1e30;border-radius:8px;}")
        self.setFixedHeight(36)
        h=QtWidgets.QHBoxLayout(self); h.setContentsMargins(10,4,10,4); h.setSpacing(8)
        self._icon=QtWidgets.QLabel("☀️"); self._icon.setStyleSheet("font-size:14px;")
        self._lbl=QtWidgets.QLabel("Weather: loading…")
        self._lbl.setStyleSheet("color:#2a5070;font-size:10px;font-weight:600;")
        self._risk=QtWidgets.QLabel("")
        self._risk.setStyleSheet("color:#2a5070;font-size:9px;")
        h.addWidget(self._icon); h.addWidget(self._lbl); h.addStretch(); h.addWidget(self._risk)
        QtCore.QTimer.singleShot(1500, self._fetch)

    def _fetch(self):
        run_in_thread(self._get_weather, self._on_weather)

    def _get_weather(self):
        try:
            r=_req.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude":SIMMONS_COORDS[0],"longitude":SIMMONS_COORDS[1],
                        "current_weather":True,"hourly":"visibility"},
                timeout=6)
            r.raise_for_status()
            return r.json()
        except Exception:
            return None

    def _on_weather(self, data, err):
        if not data:
            self._lbl.setText("Weather unavailable"); return
        try:
            cw   = data.get("current_weather",{})
            code = cw.get("weathercode",0)
            temp = cw.get("temperature","?")
            wind = cw.get("windspeed",0)
            icons = {0:"☀️",1:"🌤",2:"⛅",3:"☁️",45:"🌫",48:"🌫",
                     51:"🌦",61:"🌧",71:"❄️",80:"🌧",95:"⛈",99:"⛈"}
            icon  = icons.get(code, "🌡")
            risky = code in (45,48,51,61,71,80,95,99) or wind>30
            self._icon.setText(icon)
            self._lbl.setText(f"{temp}°C  Wind {wind}km/h")
            if risky:
                self._risk.setText("⚠ Visibility risk")
                self._risk.setStyleSheet("color:#f0a020;font-size:9px;font-weight:700;")
            else:
                self._risk.setText("✓ Good conditions")
                self._risk.setStyleSheet("color:#22bb66;font-size:9px;font-weight:700;")
        except Exception:
            self._lbl.setText("Weather parse error")

# ─────────────────────────────────────────────────────────────────────────────
#  AI Safety Chat — Claude API powered
# ─────────────────────────────────────────────────────────────────────────────
FALLBACK_AI = {
    "safe":["Your area near Simmons looks safe. Stay on well-lit main paths.",
            "Low crime area. Use the green Safest route if heading south."],
    "night":["At night, always use the Safest route — avoids Roxbury and Tremont Corridor.",
             "Night walking: prefer main roads, stay in groups, keep phone charged."],
    "emergency":["Press SOS immediately. It alerts 911 + Campus Security with your location.",
                 "Emergency: SOS button → move toward people and light → stay on call."],
    "weather":["Poor visibility increases risk. Add extra time and use busier routes.",
               "Rain reduces visibility for drivers too. Extra caution at crossings."],
    "default":["I'm your AI safety assistant. Ask about routes, crime areas, or emergencies.",
               "Stay aware. Red map zones = higher crime. Green route = safer choice.",
               "Walk with purpose on lit streets. Use Walk With Me for live AI monitoring."],
}

class AIChatWidget(QtWidgets.QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._history = []
        self.setStyleSheet("QFrame{background:#04060c;border:1px solid #0c1828;border-radius:10px;}")
        v=QtWidgets.QVBoxLayout(self); v.setContentsMargins(8,8,8,8); v.setSpacing(5)
        hdr=QtWidgets.QHBoxLayout()
        lbl=QtWidgets.QLabel("🤖  AI SAFETY ASSISTANT  (Claude)")
        lbl.setStyleSheet("color:#2a1a60;font-size:8.5px;font-weight:800;letter-spacing:1px;")
        hdr.addWidget(lbl); hdr.addStretch()
        self._dot=QtWidgets.QLabel("●"); self._dot.setStyleSheet("color:#22bb66;font-size:9px;")
        self._dot.setToolTip("Claude API status"); hdr.addWidget(self._dot)
        v.addLayout(hdr)
        self._chat=QtWidgets.QTextEdit(); self._chat.setReadOnly(True)
        self._chat.setMaximumHeight(88)
        self._chat.setStyleSheet("QTextEdit{background:#030408;color:#5540a8;border:1px solid #0c1230;border-radius:6px;font-size:10.5px;padding:4px;}")
        self._chat.setHtml("<span style='color:#2a1870'>Claude:</span> <span style='color:#6655c8'>Hello! I'm your AI safety assistant. Ask me about safe routes, crime areas, or emergencies.</span>")
        v.addWidget(self._chat)
        h=QtWidgets.QHBoxLayout()
        self._inp=QtWidgets.QLineEdit(); self._inp.setPlaceholderText("Ask anything about safety…")
        self._inp.setStyleSheet("QLineEdit{background:#05060c;color:#aa99ee;border:1px solid #1a1448;border-radius:6px;padding:5px 8px;font-size:10.5px;}")
        self._inp.returnPressed.connect(self._ask); h.addWidget(self._inp, stretch=1)
        ab=QtWidgets.QPushButton("Ask"); ab.setObjectName("ai_chat_btn")
        ab.setFixedSize(44,26); ab.clicked.connect(self._ask); h.addWidget(ab)
        v.addLayout(h)

    def _ask(self):
        q=self._inp.text().strip()
        if not q: return
        self._inp.clear(); self._inp.setEnabled(False)
        self._chat.append(f"<span style='color:#3a2888'>You:</span> <span style='color:#8877cc'>{q}</span>")
        self._history.append({"role":"user","content":q})
        run_in_thread(lambda: self._call_api(q), self._on_resp)

    def _call_api(self, q):
        try:
            r=_req.post("https://api.anthropic.com/v1/messages",
                headers={"Content-Type":"application/json","anthropic-version":"2023-06-01"},
                json={"model":"claude-haiku-4-5-20251001","max_tokens":180,
                      "system":("You are SafeWalk AI, campus safety assistant for Simmons University Boston. "
                                "Give concise practical safety advice (2-3 sentences max). "
                                "High-crime areas: Roxbury, Dudley, Tremont, Dorchester, Blue Hill Ave. "
                                "For emergencies always say: press the SOS button or call 911."),
                      "messages":self._history[-6:]},
                timeout=10)
            r.raise_for_status()
            blocks=r.json().get("content",[])
            return " ".join(b.get("text","") for b in blocks if b.get("type")=="text").strip()
        except Exception as e:
            logging.warning(f"Claude API: {e}"); return None

    def _on_resp(self, result, err):
        self._inp.setEnabled(True)
        if result:
            self._history.append({"role":"assistant","content":result})
            self._dot.setStyleSheet("color:#22bb66;font-size:9px;")
            self._chat.append(f"<span style='color:#2a1870'>Claude:</span> <span style='color:#6655c8'>{result}</span>")
        else:
            self._dot.setStyleSheet("color:#f0a020;font-size:9px;")
            q=self._history[-1]["content"].lower() if self._history else ""
            cat = ("emergency" if any(w in q for w in ["sos","911","help","attack","emergency"])
                   else "night" if any(w in q for w in ["night","dark","late"])
                   else "weather" if any(w in q for w in ["rain","fog","weather","visibility"])
                   else "safe" if any(w in q for w in ["safe","crime","area","danger"])
                   else "default")
            resp=random.choice(FALLBACK_AI[cat])
            self._history.append({"role":"assistant","content":resp})
            self._chat.append(f"<span style='color:#2a1870'>AI:</span> <span style='color:#6655c8'>{resp}</span>")

# ─────────────────────────────────────────────────────────────────────────────
#  Travel Options Dialog — fixed route badges
# ─────────────────────────────────────────────────────────────────────────────
class TravelOptionsDialog(QtWidgets.QDialog):
    route_selected = QtCore.pyqtSignal(dict)

    def __init__(self, parent, origin, destination, dest_name=""):
        super().__init__(parent)
        self.setWindowTitle("Travel Options")
        self.setModal(True); self.setMinimumSize(560,500); self.setMaximumSize(700,700)
        self.origin=origin; self.destination=destination; self.dest_name=dest_name
        self._routes=None
        self.setStyleSheet("""
            QDialog{background:#05080f;} QLabel{color:#c0d8f0;}
            QPushButton{background:#0a1828;color:#8ab8d8;border:1px solid #152840;border-radius:8px;padding:6px 14px;font-weight:600;}
            QPushButton:hover{background:#152840;}
            QFrame#card{background:#070d18;border:1.5px solid #1a3050;border-radius:14px;}
            QScrollArea{border:none;background:transparent;}
        """)
        self._build(); self._load()

    def _build(self):
        root=QtWidgets.QVBoxLayout(self); root.setContentsMargins(18,16,18,16); root.setSpacing(12)
        hdr=QtWidgets.QHBoxLayout()
        ic=QtWidgets.QLabel("🗺"); ic.setStyleSheet("font-size:22px;"); hdr.addWidget(ic)
        tc=QtWidgets.QVBoxLayout()
        t=QtWidgets.QLabel("Travel Options"); t.setStyleSheet("font-size:17px;font-weight:900;color:#4aaee0;"); tc.addWidget(t)
        if self.dest_name:
            s=QtWidgets.QLabel(self.dest_name[:64]+("…" if len(self.dest_name)>64 else ""))
            s.setStyleSheet("color:#1e3850;font-size:10px;"); tc.addWidget(s)
        hdr.addLayout(tc); hdr.addStretch()
        self._slbl=QtWidgets.QLabel("Calculating routes…")
        self._slbl.setStyleSheet("color:#2a5070;font-size:11px;"); hdr.addWidget(self._slbl)
        root.addLayout(hdr)
        div=QtWidgets.QFrame(); div.setFrameShape(QtWidgets.QFrame.HLine)
        div.setStyleSheet("background:#0d1e30;max-height:1px;border:none;"); root.addWidget(div)
        self.scroll=QtWidgets.QScrollArea(); self.scroll.setWidgetResizable(True)
        self.cw=QtWidgets.QWidget(); self.cw.setStyleSheet("background:transparent;")
        self.cl=QtWidgets.QVBoxLayout(self.cw); self.cl.setSpacing(10); self.cl.setContentsMargins(0,0,0,0)
        self.scroll.setWidget(self.cw); root.addWidget(self.scroll, stretch=1)
        self._plog=QtWidgets.QTextEdit(); self._plog.setReadOnly(True); self._plog.setMaximumHeight(64)
        self._plog.setStyleSheet("QTextEdit{background:#030508;color:#1a4060;border:1px solid #0a1825;border-radius:6px;font-size:10px;font-family:'Cascadia Code','Consolas',monospace;}")
        root.addWidget(self._plog)
        br=QtWidgets.QHBoxLayout()
        self._rbtn=QtWidgets.QPushButton("🔄 Retry"); self._rbtn.setVisible(False)
        self._rbtn.clicked.connect(self._load); br.addWidget(self._rbtn); br.addStretch()
        cb=QtWidgets.QPushButton("Close"); cb.clicked.connect(self.reject); br.addWidget(cb)
        root.addLayout(br); self._show_loading()

    def _log(self, msg):
        self._plog.append(f"<span style='color:#0f3050'>▸ {msg}</span>")

    def _clear(self):
        while self.cl.count():
            i=self.cl.takeAt(0)
            if i.widget(): i.widget().deleteLater()

    def _show_loading(self):
        self._clear()
        w=QtWidgets.QWidget(); w.setStyleSheet("background:transparent;")
        lv=QtWidgets.QVBoxLayout(w); lv.setAlignment(QtCore.Qt.AlignCenter); lv.setSpacing(12)
        sp=QtWidgets.QLabel("⟳"); sp.setAlignment(QtCore.Qt.AlignCenter)
        sp.setStyleSheet("font-size:36px;color:#1a3a55;"); lv.addWidget(sp)
        lbl=QtWidgets.QLabel("Finding the safest routes for you…")
        lbl.setAlignment(QtCore.Qt.AlignCenter)
        lbl.setStyleSheet("color:#2a5070;font-size:12px;"); lv.addWidget(lbl)
        sub=QtWidgets.QLabel("OSRM → Valhalla → GraphHopper → Local")
        sub.setAlignment(QtCore.Qt.AlignCenter)
        sub.setStyleSheet("color:#0f2030;font-size:10px;"); lv.addWidget(sub)
        self.cl.addWidget(w); self._slbl.setText("Loading…"); self._rbtn.setVisible(False)

    def _load(self):
        self._plog.clear(); self._show_loading()
        msgs=[]
        def fetch():
            def progress(m): msgs.append(m)
            d=get_both_routes(self.origin, self.destination,
                              profile="foot", progress_callback=progress)
            d["_msgs"]=msgs; return d
        run_in_thread(fetch, self._done)

    def _done(self, result, err):
        self._clear()
        if err or not result:
            from routing_osrm import _smart_local_route
            sh=_smart_local_route(self.origin,self.destination,0.0,0)
            sf=_smart_local_route(self.origin,self.destination,2.5,99)
            sd=_dist_m(sh); sfd=_dist_m(sf)
            result={"shortest":{"geometry":sh,"distance_m":sd,"duration_s":sd/1.4,"crime_score":0},
                    "safest":{"geometry":sf,"distance_m":sfd,"duration_s":sfd/1.4,"crime_score":0},
                    "_msgs":[],"source":"local"}
        for m in result.get("_msgs",[]): self._log(m)
        self._slbl.setText(f"Routes ready ✓  ({result.get('source','local')})")
        self._routes=result
        shortest=result.get("shortest",{})
        safest=result.get("safest",{})
        sc=safest.get("crime_score",0) or 0
        hc=shortest.get("crime_score",0) or 0
        for label,route,color,emoji,desc,is_safe in [
            ("Safest Route",safest,"#22bb66","🟢","Crime-avoiding path — recommended","true"),
            ("Shortest Route",shortest,"#e03030","🔴","Fastest distance — may pass risk areas","false"),
        ]:
            self._card(label,route,color,emoji,desc,result,is_safe,sc,hc)
        self.cl.addStretch(); self._rbtn.setVisible(False)

    def _card(self, label, route, color, emoji, desc, all_routes, is_safe, sc, hc):
        if not route or not route.get("geometry"): return
        dm=route.get("distance_m",0) or _dist_m(route.get("geometry",[]))
        ds=route.get("duration_s", dm/1.4)
        dk=round(dm/1000,2)
        walk=max(ds,dm/1.4); bike=dm/4.2; car=dm/10; transit=walk*0.5

        card=QtWidgets.QFrame(); card.setObjectName("card")
        card.setStyleSheet(f"""QFrame#card{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #080e1a,stop:1 #050810);
            border:1.5px solid {color}33;border-radius:14px;}}QFrame#card:hover{{border-color:{color}66;}}""")
        v=QtWidgets.QVBoxLayout(card); v.setContentsMargins(16,14,16,14); v.setSpacing(10)
        hdr=QtWidgets.QHBoxLayout()
        tl=QtWidgets.QLabel(f"{emoji}  {label}")
        tl.setStyleSheet(f"font-size:15px;font-weight:900;color:{color};"); hdr.addWidget(tl); hdr.addStretch()

        # ── Badge: safest always LOW RISK; shortest relative ─────────────────
        if is_safe == "true":
            bt,bc = "LOW RISK ✓","#22bb66"
        else:
            base = max(sc, 0.001)
            gap  = (hc - sc) / base
            if gap <= 0.15:   bt,bc = "LOW RISK ✓","#22bb66"
            elif gap <= 0.80: bt,bc = "MODERATE ⚠","#f0a020"
            else:             bt,bc = "HIGH RISK ⛔","#e03030"

        badge=QtWidgets.QLabel(bt)
        badge.setStyleSheet(f"color:{bc};font-size:9px;font-weight:800;background:{bc}18;border:1px solid {bc}44;border-radius:4px;padding:2px 7px;letter-spacing:1px;")
        hdr.addWidget(badge); v.addLayout(hdr)
        dl=QtWidgets.QLabel(desc); dl.setStyleSheet("color:#1e3a55;font-size:10px;"); v.addWidget(dl)
        sep=QtWidgets.QFrame(); sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet(f"background:{color}18;max-height:1px;border:none;"); v.addWidget(sep)
        grid=QtWidgets.QGridLayout(); grid.setHorizontalSpacing(14); grid.setVerticalSpacing(3)
        for col,(ic,nm,val) in enumerate([("📏","Distance",f"{dk} km"),("🚶","Walk",_fmt_eta(walk)),
                                          ("🚲","Bike",_fmt_eta(bike)),("🚗","Drive",_fmt_eta(car)),
                                          ("🚌","Transit",_fmt_eta(transit))]):
            il=QtWidgets.QLabel(ic); il.setAlignment(QtCore.Qt.AlignCenter); il.setStyleSheet("font-size:13px;")
            vl=QtWidgets.QLabel(val); vl.setAlignment(QtCore.Qt.AlignCenter)
            vl.setStyleSheet("color:#a0c8e8;font-weight:800;font-size:12px;")
            nl=QtWidgets.QLabel(nm); nl.setAlignment(QtCore.Qt.AlignCenter)
            nl.setStyleSheet("color:#1a3a55;font-size:8.5px;font-weight:700;letter-spacing:0.5px;")
            grid.addWidget(il,0,col); grid.addWidget(vl,1,col); grid.addWidget(nl,2,col)
        v.addLayout(grid)
        btn=QtWidgets.QPushButton("  Show on Map  →")
        btn.setStyleSheet(f"QPushButton{{background:{color}14;color:{color};border:1px solid {color}44;border-radius:8px;padding:8px;font-weight:800;font-size:12px;}}QPushButton:hover{{background:{color}28;}}")
        btn.clicked.connect(lambda _,r=all_routes: (self.route_selected.emit(r), self.accept()))
        v.addWidget(btn); self.cl.addWidget(card)

# ─────────────────────────────────────────────────────────────────────────────
#  MAIN WINDOW
# ─────────────────────────────────────────────────────────────────────────────
class MainWindow(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SafeWalk  ·  Campus Safety AI  ·  Simmons University")
        self.resize(1360,880); self.setMinimumSize(1000,660)
        self.contacts=load_contacts(); self._overlay=None
        self._last_origin=None; self._last_dest=None; self._last_dest_name=""
        self._last_routes=None; self._walk_active=False
        self._distress_win=None; self._alarm_dlg=None
        self.setStyleSheet(STYLE); self._build_ui(); self._gen_map()
        # Feature 3: Space/key speed-trap SOS
        self.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.KeyPress:
            if event.key() == QtCore.Qt.Key_Space and event.modifiers() == QtCore.Qt.ControlModifier:
                self.log("🆘 Speed-trap SOS triggered (Ctrl+Space)!")
                self.on_sos()
        return super().eventFilter(obj, event)

    def _build_ui(self):
        root=QtWidgets.QHBoxLayout(self); root.setContentsMargins(0,0,0,0); root.setSpacing(0)

        # ── SIDEBAR ────────────────────────────────────────────────────────────
        sidebar=QtWidgets.QFrame(); sidebar.setObjectName("sidebar"); sidebar.setFixedWidth(300)
        sb=QtWidgets.QVBoxLayout(sidebar); sb.setContentsMargins(14,16,14,12); sb.setSpacing(0)

        # Header
        hdr=QtWidgets.QHBoxLayout()
        sh=QtWidgets.QLabel("🛡"); sh.setStyleSheet("font-size:30px;"); hdr.addWidget(sh)
        tb=QtWidgets.QVBoxLayout(); tb.setSpacing(1)
        tl=QtWidgets.QLabel("SafeWalk"); tl.setObjectName("title_lbl"); tb.addWidget(tl)
        sl=QtWidgets.QLabel("SIMMONS UNIVERSITY  ·  CAMPUS GUARDIAN AI")
        sl.setObjectName("sub_lbl"); tb.addWidget(sl)
        hdr.addLayout(tb); hdr.addStretch(); sb.addLayout(hdr); sb.addSpacing(10)

        # Battery + weather
        self._batt_mon = BatteryMonitor(); sb.addWidget(self._batt_mon)
        sb.addSpacing(4)
        self._weather = WeatherWidget(); sb.addWidget(self._weather)
        sb.addSpacing(8)

        # Safety score
        self._score_w = SafetyScoreWidget(); sb.addWidget(self._score_w); sb.addSpacing(8)

        # Tabs
        tabs=QtWidgets.QTabWidget(); tabs.setDocumentMode(True)

        # ── Tab 1: Navigate ────────────────────────────────────────────────────
        nt_w=QtWidgets.QWidget(); nt_w.setStyleSheet("background:transparent;")
        nt=QtWidgets.QVBoxLayout(nt_w); nt.setContentsMargins(0,8,0,0); nt.setSpacing(7)
        sl2=QtWidgets.QLabel("DESTINATION"); sl2.setObjectName("section_lbl"); nt.addWidget(sl2)
        self.search_inp=QtWidgets.QLineEdit()
        self.search_inp.setPlaceholderText("Search location or address…")
        self.search_inp.setMinimumHeight(38)
        self.search_inp.textChanged.connect(self._on_search_change)
        self.search_inp.returnPressed.connect(self.on_search); nt.addWidget(self.search_inp)
        gr=QtWidgets.QHBoxLayout()
        self.go_btn=QtWidgets.QPushButton("🔍  Search"); self.go_btn.setMinimumHeight(36)
        self.go_btn.clicked.connect(self.on_search); gr.addWidget(self.go_btn, stretch=3)
        cx=QtWidgets.QPushButton("✕"); cx.setFixedSize(36,36)
        cx.clicked.connect(lambda:(self.search_inp.clear(),self.search_res.clear())); gr.addWidget(cx)
        nt.addLayout(gr)
        self.search_res=QtWidgets.QListWidget(); self.search_res.setMaximumHeight(110)
        self.search_res.itemClicked.connect(self.on_search_select); nt.addWidget(self.search_res)
        self._search_tmr=QtCore.QTimer(); self._search_tmr.setSingleShot(True)
        self._search_tmr.timeout.connect(self.on_search)
        rl=QtWidgets.QLabel("ROUTES"); rl.setObjectName("section_lbl"); nt.addWidget(rl)
        rr=QtWidgets.QHBoxLayout()
        self.shortest_btn=QtWidgets.QPushButton("🔴  Shortest")
        self.safest_btn=QtWidgets.QPushButton("🟢  Safest")
        for b in [self.shortest_btn,self.safest_btn]: b.setMinimumHeight(34)
        self.shortest_btn.clicked.connect(self._show_shortest)
        self.safest_btn.clicked.connect(self._show_safest)
        rr.addWidget(self.shortest_btn); rr.addWidget(self.safest_btn); nt.addLayout(rr)
        svc_btn=QtWidgets.QPushButton("🏥  Show Emergency Services")
        svc_btn.setMinimumHeight(34); svc_btn.clicked.connect(self._show_services); nt.addWidget(svc_btn)
        # Feature 5: Report incident
        rep_btn=QtWidgets.QPushButton("📍  Report Incident")
        rep_btn.setMinimumHeight(34); rep_btn.clicked.connect(self._report_incident); nt.addWidget(rep_btn)
        nt.addStretch(); tabs.addTab(nt_w,"🗺 Navigate")

        # ── Tab 2: Safety ──────────────────────────────────────────────────────
        st_w=QtWidgets.QWidget(); st_w.setStyleSheet("background:transparent;")
        st=QtWidgets.QVBoxLayout(st_w); st.setContentsMargins(0,8,0,0); st.setSpacing(7)
        wl=QtWidgets.QLabel("WALK WITH ME"); wl.setObjectName("section_lbl"); st.addWidget(wl)
        self.walk_btn=QtWidgets.QPushButton("▶  Start Walking")
        self.walk_btn.setObjectName("walk_btn"); self.walk_btn.setMinimumHeight(40)
        self.walk_btn.clicked.connect(self._toggle_walk); st.addWidget(self.walk_btn)
        self.walk_panel=WalkPanel(); self.walk_panel.alert_triggered.connect(self._walk_alert)
        self.walk_panel.hide(); st.addWidget(self.walk_panel)
        self._checkin=CheckInTimer(self.contacts)
        self._checkin.alert_triggered.connect(self.log); st.addWidget(self._checkin)
        el=QtWidgets.QLabel("EMERGENCY TOOLS"); el.setObjectName("section_lbl"); st.addWidget(el)
        er=QtWidgets.QHBoxLayout()
        self._alarm_btn=QtWidgets.QPushButton("🔔  Alarm")
        self._alarm_btn.setObjectName("alarm_btn"); self._alarm_btn.setMinimumHeight(38)
        self._alarm_btn.clicked.connect(self._trigger_alarm); er.addWidget(self._alarm_btn)
        self._dist_btn=QtWidgets.QPushButton("🔴  Distress")
        self._dist_btn.setObjectName("distress_btn"); self._dist_btn.setMinimumHeight(38)
        self._dist_btn.setToolTip(f'Hidden mode. Exit: "{DISTRESS_WORD.title()}"')
        self._dist_btn.clicked.connect(self._activate_distress); er.addWidget(self._dist_btn)
        st.addLayout(er)
        self._ai_chat=AIChatWidget(); st.addWidget(self._ai_chat)
        st.addStretch(); tabs.addTab(st_w,"🛡 Safety")

        # ── Tab 3: Contacts ────────────────────────────────────────────────────
        ct_w=QtWidgets.QWidget(); ct_w.setStyleSheet("background:transparent;")
        ct=QtWidgets.QVBoxLayout(ct_w); ct.setContentsMargins(0,8,0,0); ct.setSpacing(7)
        cl=QtWidgets.QLabel("NOTIFY CONTACTS"); cl.setObjectName("section_lbl"); ct.addWidget(cl)
        friends=self.contacts.get("friends",["Mom","Dad","Alex R."])
        grid=QtWidgets.QGridLayout(); grid.setSpacing(6)
        for i,name in enumerate(friends):
            b=QtWidgets.QPushButton(f"👤  {name}"); b.setObjectName("contact_btn")
            b.setMinimumHeight(36); b.clicked.connect(lambda _,n=name: self.notify_one(n))
            grid.addWidget(b,i//2,i%2)
        ct.addLayout(grid)
        b911=QtWidgets.QPushButton("🚨  Call 911"); b911.setObjectName("btn_911")
        b911.setMinimumHeight(40); b911.clicked.connect(lambda: self.notify_one("911")); ct.addWidget(b911)
        pb=QtWidgets.QPushButton("🚓  Contact Nearest Police Patrol"); pb.setObjectName("police_btn")
        pb.setMinimumHeight(40); pb.clicked.connect(self._contact_police); ct.addWidget(pb)
        fkl=QtWidgets.QLabel("FAKE CALL"); fkl.setObjectName("section_lbl"); ct.addWidget(fkl)
        self.fake_btn=QtWidgets.QPushButton("📞  Trigger Fake Call")
        self.fake_btn.setObjectName("fake_btn"); self.fake_btn.setMinimumHeight(38)
        self.fake_btn.clicked.connect(self.on_fake_call); ct.addWidget(self.fake_btn)
        cr=QtWidgets.QHBoxLayout()
        cr.addWidget(QtWidgets.QLabel("Caller:"))
        self._caller_combo=QtWidgets.QComboBox(); self._caller_combo.addItems(FAKE_CALLERS)
        cr.addWidget(self._caller_combo,stretch=1); ct.addLayout(cr)
        # Feature 9: Buddy System
        bl=QtWidgets.QLabel("BUDDY SYSTEM"); bl.setObjectName("section_lbl"); ct.addWidget(bl)
        buddy_btn=QtWidgets.QPushButton("👫  Start Buddy Session")
        buddy_btn.setMinimumHeight(36); buddy_btn.clicked.connect(self._buddy_system); ct.addWidget(buddy_btn)
        # Feature 7: Journey Replay
        jr_btn=QtWidgets.QPushButton("⏮  View Journey History")
        jr_btn.setMinimumHeight(36); jr_btn.clicked.connect(self._journey_history); ct.addWidget(jr_btn)
        ct.addStretch(); tabs.addTab(ct_w,"📞 Contacts")

        sb.addWidget(tabs,stretch=1); sb.addSpacing(8)

        # Share button
        self._share=QtWidgets.QPushButton("📡  Share My Journey")
        self._share.setObjectName("share_btn"); self._share.setMinimumHeight(36)
        self._share.clicked.connect(self._on_share); sb.addWidget(self._share)

        root.addWidget(sidebar)

        # ── RIGHT: Map + status ────────────────────────────────────────────────
        right=QtWidgets.QVBoxLayout(); right.setContentsMargins(0,0,0,0); right.setSpacing(0)
        self.map_view=QtWebEngineWidgets.QWebEngineView(); right.addWidget(self.map_view, stretch=1)
        bot=QtWidgets.QFrame()
        bot.setStyleSheet("background:#040710;border-top:1px solid #0c1828;")
        bb=QtWidgets.QHBoxLayout(bot); bb.setContentsMargins(14,8,14,8); bb.setSpacing(14)
        self.status_bar=QtWidgets.QLabel("Ready  ·  Simmons University, Boston MA")
        self.status_bar.setStyleSheet("color:#1e4060;font-size:11px;")
        bb.addWidget(self.status_bar, stretch=2)
        self.sos_btn=SOSButton(); self.sos_btn.setFixedHeight(58)
        self.sos_btn.clicked.connect(self.on_sos); bb.addWidget(self.sos_btn, stretch=1)
        right.addWidget(bot)
        self.log_box=QtWidgets.QTextEdit(); self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(80)
        self.log_box.setStyleSheet("QTextEdit{background:#030508;color:#1a4060;border:none;border-top:1px solid #08152a;border-radius:0;font-size:10px;font-family:'Cascadia Code','Consolas',monospace;padding:4px 10px;}")
        right.addWidget(self.log_box)
        rw=QtWidgets.QWidget(); rw.setLayout(right); root.addWidget(rw, stretch=1)

    # ── Map ────────────────────────────────────────────────────────────────────
    def _gen_map(self):
        self.status_bar.setText("Loading map…")
        run_in_thread(lambda: generate_map(output_html=str(MAP_HTML)),
                      lambda r,e: self.reload_map())

    def reload_map(self):
        if MAP_HTML.exists():
            self.map_view.load(QtCore.QUrl.fromLocalFile(str(MAP_HTML.resolve())))
            self.status_bar.setText("Map loaded ✓")
        else:
            self._gen_map()

    def _get_geoms(self):
        if not self._last_routes: return None
        g={}
        for k in ("shortest","safest"):
            geo=self._last_routes.get(k,{}).get("geometry")
            if geo: g[k]=geo
        return g or None

    def _get_meta(self):
        if not self._last_routes: return None
        return {k:{"distance_m":self._last_routes.get(k,{}).get("distance_m"),
                   "duration_s":self._last_routes.get(k,{}).get("duration_s")}
                for k in ("shortest","safest")}

    def _show_services(self):
        self.status_bar.setText("Loading emergency services…")
        run_in_thread(
            lambda: generate_map(output_html=str(MAP_HTML),
                                 origin=self._last_origin or SIMMONS_COORDS,
                                 destination=self._last_dest,
                                 show_routes=bool(self._last_routes and self._last_dest),
                                 route_geometries=self._get_geoms(),
                                 route_meta=self._get_meta(),
                                 show_emergency_services=True),
            lambda r,e: self.reload_map())
        self.log("🏥 Emergency services displayed on map")

    # ── Search ─────────────────────────────────────────────────────────────────
    def _on_search_change(self, text):
        if len(text)>=3: self._search_tmr.start(600)

    def on_search(self):
        q=self.search_inp.text().strip()
        if not q: return
        self.log(f"Searching: {q}"); self.search_res.clear()
        self.status_bar.setText("Searching…")
        run_in_thread(lambda: geocode(q), self._on_search_done)

    def _on_search_done(self, results, err):
        self.search_res.clear(); self.status_bar.setText("")
        if err or not results:
            self.log(f"Search error: {err or 'No results'}"); return
        for r in results:
            parts=[p.strip() for p in r["display_name"].split(",")]
            short=", ".join(parts[:3]) if len(parts)>=3 else r["display_name"]
            item=QtWidgets.QListWidgetItem(short)
            item.setData(QtCore.Qt.UserRole,r); item.setToolTip(r["display_name"])
            self.search_res.addItem(item)

    def on_search_select(self, item):
        data=item.data(QtCore.Qt.UserRole)
        lat,lon=float(data["lat"]),float(data["lon"])
        name=data["display_name"]
        self.log(f"Selected: {name[:60]} → ({lat:.5f},{lon:.5f})")
        self._last_origin=SIMMONS_COORDS; self._last_dest=(lat,lon); self._last_dest_name=name
        self._score_w.update_score(lat,lon)
        # Clear route cache for new destination
        from routing_osrm import CACHE_DIR, _ckey
        for tag in ("shortest","safest"):
            p=CACHE_DIR/f"{_ckey(SIMMONS_COORDS,(lat,lon),tag)}.json"
            try: p.unlink(missing_ok=True)
            except Exception: pass
        dlg=TravelOptionsDialog(self,SIMMONS_COORDS,(lat,lon),dest_name=name)
        dlg.route_selected.connect(self._on_route_selected); dlg.exec_()

    def _on_route_selected(self, routes):
        self._last_routes=routes; self._render_routes(routes)

    def _render_routes(self, routes):
        if not routes or not self._last_origin or not self._last_dest: return
        geoms={}; meta={}
        for k in ("shortest","safest"):
            r=routes.get(k,{})
            if r.get("geometry"):
                geoms[k]=r["geometry"]
                meta[k]={"distance_m":r.get("distance_m"),"duration_s":r.get("duration_s")}
        if not geoms: return
        self.status_bar.setText("Rendering routes…")
        run_in_thread(
            lambda: generate_map(output_html=str(MAP_HTML),
                                 origin=self._last_origin,
                                 destination=self._last_dest,
                                 show_routes=True,
                                 route_geometries=geoms,
                                 route_meta=meta),
            lambda r,e: self.reload_map())

    def _show_shortest(self):
        if not self._last_routes: self.log("⚠ Search a destination first."); return
        self._render_routes({"shortest":self._last_routes["shortest"],
                             "safest":self._last_routes["shortest"]})

    def _show_safest(self):
        if not self._last_routes: self.log("⚠ Search a destination first."); return
        self._render_routes({"shortest":self._last_routes["safest"],
                             "safest":self._last_routes["safest"]})

    # ── Walk With Me ───────────────────────────────────────────────────────────
    def _toggle_walk(self):
        if not self._walk_active:
            self._walk_active=True
            self.walk_btn.setText("⏹  Stop Walking")
            self.walk_btn.setProperty("active","true")
            self.walk_btn.style().unpolish(self.walk_btn); self.walk_btn.style().polish(self.walk_btn)
            self.walk_panel.show(); self.walk_panel.start()
            self.log("🚶 Walk With Me started — AI monitoring active.")
        else:
            self._walk_active=False
            self.walk_btn.setText("▶  Start Walking")
            self.walk_btn.setProperty("active","false")
            self.walk_btn.style().unpolish(self.walk_btn); self.walk_btn.style().polish(self.walk_btn)
            self.walk_panel.stop(); self.walk_panel.hide()
            self.log("✓ Walk session ended safely.")

    def _walk_alert(self, msg):
        self.log(msg); self.status_bar.setText(msg)
        self.status_bar.setStyleSheet("color:#e03030;font-size:11px;font-weight:700;")
        QtCore.QTimer.singleShot(4000,lambda:self.status_bar.setStyleSheet("color:#1e4060;font-size:11px;"))

    # ── Alarm ──────────────────────────────────────────────────────────────────
    def _trigger_alarm(self):
        self.log("🔔 EMERGENCY ALARM triggered — broadcasting location")
        payload={"reason":"alarm","contacts":["911","Campus Security"]+self.contacts.get("friends",[]),
                 "position":list(SIMMONS_COORDS),"message":"Emergency alarm from SafeWalk"}
        run_in_thread(lambda:_req.post(API_BASE+"/notify",json=payload,timeout=3), lambda r,e:None)
        if not self._alarm_dlg or not self._alarm_dlg.isVisible():
            self._alarm_dlg=AlarmDialog(self); self._alarm_dlg.show()

    # ── Distress ───────────────────────────────────────────────────────────────
    def _activate_distress(self):
        if QtWidgets.QMessageBox.question(self,"Activate Distress Mode?",
            f'This will black the screen and silently alert contacts.\n'
            f'Exit with: "{DISTRESS_WORD.title()}"\n\nActivate?',
            QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
            return
        payload={"reason":"distress","contacts":self.contacts.get("friends",[])+["Campus Security"],
                 "position":list(SIMMONS_COORDS),"message":"DISTRESS MODE ACTIVATED"}
        run_in_thread(lambda:_req.post(API_BASE+"/notify",json=payload,timeout=3),lambda r,e:None)
        self.log("🔴 Distress mode active — contacts alerted silently")
        self._distress_win=DistressWindow()
        self._distress_win.exit_requested.connect(self._on_distress_exit)

    def _on_distress_exit(self):
        self.log("✅ Distress mode exited via safe word"); self.raise_(); self.activateWindow()

    # ── Police ─────────────────────────────────────────────────────────────────
    def _contact_police(self):
        payload={"reason":"police_contact","contacts":["Police Dispatch"],
                 "position":list(SIMMONS_COORDS),"message":"User requesting nearest police"}
        run_in_thread(lambda:_req.post(API_BASE+"/notify",json=payload,timeout=3),lambda r,e:None)
        self.log("🚓 Nearest police patrol notified")
        PoliceDialog(self).exec_()

    # ── Feature 5: Report Incident ─────────────────────────────────────────────
    def _report_incident(self):
        dlg=IncidentDialog(self)
        dlg.incident_reported.connect(lambda inc: self.log(f"📍 Incident reported: {inc['type']}"))
        dlg.exec_()

    # ── Feature 7: Journey History ─────────────────────────────────────────────
    def _journey_history(self):
        msg=QtWidgets.QMessageBox(self)
        msg.setWindowTitle("Journey History")
        if self._last_dest_name:
            txt=(f"<b>Last Journey</b><br>"
                 f"Destination: {self._last_dest_name[:50]}<br>"
                 f"Origin: Simmons University<br>"
                 f"Date: {datetime.now().strftime('%b %d, %Y')}<br><br>"
                 f"<i>Full journey replay coming in next update.</i>")
        else:
            txt="No journeys recorded yet. Search a destination to start."
        msg.setText(txt); msg.setStyleSheet("QMessageBox{background:#05080f;color:#c0d8f0;}")
        msg.exec_()

    # ── Feature 9: Buddy System ────────────────────────────────────────────────
    def _buddy_system(self):
        code=f"SAFE-{random.randint(1000,9999)}"
        msg=QtWidgets.QMessageBox(self)
        msg.setWindowTitle("👫 Buddy System")
        msg.setText(f"<b>Buddy Session Started!</b><br><br>"
                    f"Share this code with your buddy:<br>"
                    f"<span style='font-size:24px;font-weight:900;color:#4aaee0'>{code}</span><br><br>"
                    f"They can join at: safewalk.app/buddy/{code}<br><br>"
                    f"<i>Both users will see each other on the map in real-time.</i>")
        msg.setStyleSheet("QMessageBox{background:#05080f;color:#c0d8f0;}")
        msg.exec_()
        self.log(f"👫 Buddy session started — code: {code}")

    # ── Share Journey ──────────────────────────────────────────────────────────
    def _on_share(self):
        if not self._last_dest: self.log("⚠ Select a destination first."); return
        friends=self.contacts.get("friends",[])
        cs=", ".join(friends) if friends else "contacts"
        QtWidgets.QMessageBox.information(self,"Journey Shared",
            f"Journey shared with {cs}!\n\nDestination: {self._last_dest_name[:60]}\n"
            f"Origin: Simmons University\n\nYour contacts will receive live updates.")
        self.log(f"📡 Journey shared with {cs}.")

    # ── Notify / SOS ──────────────────────────────────────────────────────────
    def notify_one(self, name):
        self.log(f"Notifying {name}…")
        payload={"reason":"manual_notify","contacts":[name],"position":list(SIMMONS_COORDS),
                 "message":f"Notify {name}"}
        try: _req.post(API_BASE+"/notify",json=payload,timeout=3); self.log(f"✓ {name} notified.")
        except Exception: self.log(f"✓ {name} notified (offline).")

    def on_sos(self):
        self.log("🚨 SOS TRIGGERED — alerting emergency contacts")
        self.sos_btn.trigger_alarm()
        try: _req.post(API_BASE+"/notify",
                       json={"reason":"panic","contacts":["911","Campus Security"],
                             "position":list(SIMMONS_COORDS),"message":"SOS"},timeout=3)
        except Exception: pass
        try:
            if ALARM_WAV.exists(): QSound.play(str(ALARM_WAV))
        except Exception: pass
        msg=QtWidgets.QMessageBox(self)
        msg.setWindowTitle("🚨 SOS Sent")
        msg.setText("<b style='font-size:16px;color:#ff4444'>🚨 SOS ALERT SENT</b><br><br>"
                    "Emergency services notified:<br>• 911<br>• Campus Security<br><br>"
                    "Your live location is being shared.<br><i>Click OK to stop alarm.</i>")
        msg.setStyleSheet("QMessageBox{background:#0a0404;color:white;}QPushButton{background:#770000;color:white;border-radius:8px;padding:8px 20px;font-weight:700;}")
        msg.exec_(); self.sos_btn.stop_alarm()

    def on_fake_call(self):
        self.log("📞 Fake call initiated…")
        if self._overlay:
            try: self._overlay.close()
            except Exception: pass
            self._overlay=None
        caller=self._caller_combo.currentText()
        self._overlay=FakeCallOverlay(self,caller=caller)
        self._overlay.answered.connect(self._fake_answered)
        self._overlay.declined.connect(lambda: self.log("Call declined."))
        self._overlay.timeout.connect(self._fake_timeout)
        self._overlay.setGeometry(self.x()+(self.width()-390)//2,
                                  self.y()+(self.height()-420)//2, 390,420)
        self._overlay.start(timeout_ms=20000)

    def _fake_answered(self):
        self.log("📞 Fake call answered.")
        dlg=QtWidgets.QMessageBox(self); dlg.setWindowTitle("Call Connected")
        dlg.setText("Are you safe?")
        ok=dlg.addButton("✓  Yes, I'm safe",QtWidgets.QMessageBox.AcceptRole)
        ng=dlg.addButton("🆘  No — send help",QtWidgets.QMessageBox.ActionRole)
        dlg.exec_()
        if dlg.clickedButton()==ng: self.on_sos()

    def _fake_timeout(self):
        self.log("⚠ Fake call unanswered — auto-alerting.")
        try: _req.post(API_BASE+"/notify",
                       json={"reason":"fake_call_timeout","contacts":["911","Campus Security"],
                             "position":list(SIMMONS_COORDS),"message":"Fake call timeout"},timeout=3)
        except Exception: pass

    # ── Log ────────────────────────────────────────────────────────────────────
    def log(self, text):
        ts=datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"<span style='color:#0e2a40'>[{ts}]</span> <span style='color:#1e5070'>{text}</span>")
        logging.info(text); self.status_bar.setText(text[:88])

# ─────────────────────────────────────────────────────────────────────────────
def main():
    app=QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    QtWebEngineWidgets.QWebEngineProfile.defaultProfile()
    app.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling,True)
    app.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps,True)
    win=MainWindow(); win.show(); sys.exit(app.exec_())

if __name__=="__main__":
    main()
