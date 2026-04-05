# api.py
from flask import Flask, request, jsonify
from datetime import datetime
import json
import os

app = Flask(__name__)
PROJECT_ROOT = os.path.dirname(__file__)
CONTACTS_FILE = os.path.join(PROJECT_ROOT, "contacts.json")

def load_contacts():
    if os.path.exists(CONTACTS_FILE):
        with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"emergency": ["617-521-1111"], "friends": ["+15551234567"]}

@app.route("/notify", methods=["POST"])
def notify():
    """
    Payload example:
    {
      "reason": "panic" | "fake_call_timeout" | "answered_false_call",
      "position": [lat, lon],
      "contacts": ["Mom", "Dad", "911"],
      "message": "Optional message text"
    }
    """
    data = request.get_json(force=True)
    ts = datetime.utcnow().isoformat() + "Z"
    contacts = data.get("contacts", [])
    reason = data.get("reason", "unknown")
    pos = data.get("position", None)
    message = data.get("message", "")
    # For demo: log to file and console. Replace with Twilio / SMS / call integration.
    log_entry = {
        "timestamp": ts,
        "reason": reason,
        "contacts": contacts,
        "position": pos,
        "message": message
    }
    print("[API] Notification received:", log_entry)
    # Append to a local log
    log_path = os.path.join(PROJECT_ROOT, "notifications.log")
    with open(log_path, "a", encoding="utf-8") as lf:
        lf.write(json.dumps(log_entry) + "\n")
    # Simulate notifying emergency services if reason indicates timeout or panic
    if reason in ("panic", "fake_call_timeout"):
        # Placeholder: call 911 / campus security integration here
        print("[API] Simulating alert to 911 / campus security.")
    return jsonify({"status": "ok", "logged": True}), 200

@app.route("/contacts", methods=["GET"])
def contacts():
    return jsonify(load_contacts())

if __name__ == "__main__":
    print("Starting local notification API on http://127.0.0.1:5000")
    app.run(debug=False)
