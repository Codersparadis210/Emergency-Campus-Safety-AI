# main.py — Campus Safety v2.0 launcher
"""
Run this file: python main.py
Generates assets and launches the GUI.
"""

import sys, wave, time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
ASSETS_DIR   = PROJECT_ROOT / "assets"
ASSETS_DIR.mkdir(exist_ok=True)

ALARM_WAV     = ASSETS_DIR / "alarm.wav"
FAKE_CALL_WAV = ASSETS_DIR / "fake_call.wav"
MAP_HTML      = ASSETS_DIR / "simmons_map.html"

def generate_alarm(path: Path):
    if path.exists():
        return
    print(f"  → Generating alarm sound…")
    try:
        import numpy as np
        sr = 44100; dur = 3.0; freq = 880.0
        t   = np.linspace(0, dur, int(sr*dur), False)
        sig = np.sin(2*3.14159*freq*t)
        mod = 0.5*(1+np.sign(np.sin(2*3.14159*4*t)))
        audio = (sig*mod*0.5*32767).astype("int16")
        with wave.open(str(path), "w") as wf:
            wf.setnchannels(1); wf.setsampwidth(2)
            wf.setframerate(sr); wf.writeframes(audio.tobytes())
        print("    ✓ Alarm sound generated.")
    except ImportError:
        with wave.open(str(path), "w") as wf:
            wf.setnchannels(1); wf.setsampwidth(2)
            wf.setframerate(44100); wf.writeframes(b"\x00"*88200)
        print("    ✓ Silent alarm placeholder written.")

def generate_fake_call(path: Path):
    if path.exists():
        return
    print(f"  → Generating fake call audio…")
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 145)
        engine.save_to_file(
            "Hey! It's Sarah from campus — just making sure you got home okay. "
            "Call me back when you can. Stay safe out there!",
            str(path),
        )
        engine.runAndWait()
        print("    ✓ Fake call audio generated.")
    except Exception as e:
        with wave.open(str(path), "w") as wf:
            wf.setnchannels(1); wf.setsampwidth(2)
            wf.setframerate(44100); wf.writeframes(b"\x00"*88200)
        print(f"    ✓ Silent fake call placeholder written ({e}).")

def ensure_map():
    if MAP_HTML.exists():
        return
    print("  → Generating base campus map…")
    try:
        from map_generator import generate_map
        generate_map(output_html=str(MAP_HTML))
        print(f"    ✓ Map ready.")
    except Exception as e:
        print(f"    ⚠ Map generation failed: {e}")

if __name__ == "__main__":
    print()
    print("┌─────────────────────────────────────────┐")
    print("│   SafeWalk — Campus Safety AI  v2.0     │")
    print("│   Simmons University, Boston MA          │")
    print("└─────────────────────────────────────────┘")
    print()
    print("Initializing assets…")

    try: generate_alarm(ALARM_WAV)
    except Exception as e: print(f"  ⚠ Alarm error: {e}")

    try: generate_fake_call(FAKE_CALL_WAV)
    except Exception as e: print(f"  ⚠ Fake call error: {e}")

    try: ensure_map()
    except Exception as e: print(f"  ⚠ Map error: {e}")

    print()
    print("Launching SafeWalk…")
    time.sleep(0.2)

    import runpy
    gui_path = PROJECT_ROOT / "gui.py"
    if not gui_path.exists():
        print("ERROR: gui.py not found!")
        sys.exit(1)
    runpy.run_path(str(gui_path), run_name="__main__")
