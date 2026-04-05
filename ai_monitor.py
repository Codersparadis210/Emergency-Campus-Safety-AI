import time, threading, math, random
from geopy.distance import geodesic

class AIMonitor:
    def __init__(self, contacts, alert_callback, stop_timeout=10):
        self.contacts = contacts
        self.alert_callback = alert_callback
        self.stop_timeout = stop_timeout
        self._last_pos = None
        self._stopped_since = None
        self._running = False

    def start(self):
        self._running = True
        threading.Thread(target=self._simulate_loop, daemon=True).start()

    def stop(self):
        self._running = False

    def _simulate_loop(self):
        # Simulate GPS updates (replace with real GPS feed)
        pos = (42.3401576, -71.1029040)
        while self._running:
            # random walk
            pos = (pos[0] + (random.random()-0.5)/10000, pos[1] + (random.random()-0.5)/10000)
            self.process_position(pos)
            time.sleep(2)

    def process_position(self, pos):
        if self._last_pos:
            dist = geodesic(self._last_pos, pos).meters
            if dist < 0.5:
                if self._stopped_since is None:
                    self._stopped_since = time.time()
                elif time.time() - self._stopped_since > self.stop_timeout:
                    self.alert_callback('stopped', pos)
            else:
                self._stopped_since = None
                # detect sudden sprint
                if dist > 10:
                    self.alert_callback('sudden_move', pos)
        self._last_pos = pos
