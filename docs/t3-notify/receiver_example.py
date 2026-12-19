#!/usr/bin/env python3
"""Minimal receiver for t3-notify. Verifies the signature, prints the event.

  T3_NOTIFY_SECRET=... python3 receiver_example.py   # listens on 127.0.0.1:8799
"""
import hashlib, hmac, json, os, time
from http.server import BaseHTTPRequestHandler, HTTPServer

SECRET = os.environ["T3_NOTIFY_SECRET"].encode()
MAX_AGE = 300  # seconds; rejects replayed requests


class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        ts = self.headers.get("X-T3-Timestamp", "")
        want = "sha256=" + hmac.new(SECRET, ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        fresh = ts.isdigit() and abs(time.time() - int(ts)) < MAX_AGE
        if not (fresh and hmac.compare_digest(want, self.headers.get("X-T3-Signature", ""))):
            self.send_response(401); self.end_headers(); return
        ev = json.loads(body)
        print(f"{ev['thread']['title']}: {ev['previous_status']} -> {ev['status']}", flush=True)
        self.send_response(204); self.end_headers()

    def log_message(self, *a):
        pass


HTTPServer(("127.0.0.1", 8799), Hook).serve_forever()
