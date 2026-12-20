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
        parts = dict(p.split("=", 1) for p in
                     self.headers.get("X-T3-Notify-Signature", "").split(",") if "=" in p)
        ts = parts.get("t", "")
        want = hmac.new(SECRET, ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        fresh = ts.isdigit() and abs(time.time() - int(ts)) < MAX_AGE
        if not (fresh and hmac.compare_digest(want, parts.get("v1", ""))):
            self.send_response(401); self.end_headers(); return
        ev = json.loads(body)
        print(ev.get("thread", {}).get("title"), ev.get("status"), flush=True)
        self.send_response(204); self.end_headers()

    def log_message(self, *a):
        pass


HTTPServer(("127.0.0.1", 8799), Hook).serve_forever()
