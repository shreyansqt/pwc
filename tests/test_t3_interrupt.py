"""Tests for `pwc interrupt` against a fake T3 server on loopback."""

import base64
import contextlib
import hashlib
import io
import json
import struct
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import t3_interrupt  # noqa: E402


class FakeT3(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.runs = [{"id": "run-1", "ordinal": 1, "status": "completed"},
                     {"id": "run-2", "ordinal": 2, "status": "running"},
                     {"id": "run-3", "ordinal": 3, "status": "queued"}]
        self.commands = []
        self.refuse = False
        self.stops = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.headers["Authorization"] != "Bearer test-token":
            return self._json(401, {})
        self._json(200, {"ticket": "test-ticket"})

    def do_GET(self):
        if self.path.startswith("/ws?"):
            return self._websocket()
        if self.headers["Authorization"] != "Bearer test-token":
            return self._json(401, {})
        if "/threads/missing/" in self.path:
            return self._json(404, {})
        self._json(200, {"projection": {"runs": self.server.runs}})

    def _websocket(self):
        assert "wsTicket=test-ticket" in self.path
        assert "orchestrationProtocol=2" in self.path
        key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept",
                         base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
        self.end_headers()
        first, second = self.rfile.read(2)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self.rfile.read(2))[0]
        mask = self.rfile.read(4)
        body = self.rfile.read(length)
        message = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(body)))
        command = message["payload"]
        self.server.commands.append((message["tag"], command))
        if not self.server.refuse and self.server.stops:
            for run in self.server.runs:
                if run["id"] == command["runId"]:
                    run["status"] = "interrupted"
        exit_ = {"_tag": "Failure" if self.server.refuse else "Success"}
        reply = json.dumps({"_tag": "Exit", "requestId": message["id"], "exit": exit_}).encode()
        self.wfile.write(struct.pack("!BB", 0x81, len(reply)) + reply)
        self.wfile.flush()


class InterruptTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeT3()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.revoked = []
        for name, fake in (("server_origin", lambda: self.origin),
                           ("issue_session", lambda: ("session-1", "test-token")),
                           ("revoke_session", self.revoked.append)):
            patcher = mock.patch.object(t3_interrupt, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = t3_interrupt.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_interrupts_the_running_turn_not_the_queued_one(self):
        code, out, _ = self.run_cli("t3:thread-1", "--reason", "new plan")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out),
                         {"threadId": "thread-1", "runId": "run-2", "status": "interrupted"})
        tag, command = self.server.commands[0]
        self.assertEqual(tag, "orchestration.dispatchCommand")
        self.assertEqual((command["type"], command["runId"], command["reason"]),
                         ("run.interrupt", "run-2", "new plan"))
        self.assertEqual(self.revoked, ["session-1"])

    def test_idle_thread_sends_nothing(self):
        self.server.runs = self.server.runs[:1]
        code, out, _ = self.run_cli("thread-1")
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["status"], "no_active_run")
        self.assertEqual(self.server.commands, [])

    def test_missing_thread(self):
        code, _, err = self.run_cli("missing")
        self.assertEqual(code, 4)
        self.assertIn("thread not found", err)
        self.assertEqual(self.revoked, ["session-1"])

    def test_refused_command(self):
        self.server.refuse = True
        code, _, err = self.run_cli("thread-1")
        self.assertEqual(code, 1)
        self.assertIn("refused", err)

    def test_turn_that_does_not_stop_in_time(self):
        self.server.stops = False
        code, out, _ = self.run_cli("thread-1", "--timeout", "0")
        self.assertEqual(code, 5)
        self.assertEqual(json.loads(out)["status"], "interrupt_requested")


class ServerOriginTest(unittest.TestCase):
    def origin_for(self, origin):
        with tempfile.TemporaryDirectory() as home:
            (Path(home) / "userdata").mkdir()
            (Path(home) / "userdata" / "server-runtime.json").write_text(
                json.dumps({"origin": origin}))
            with mock.patch.dict("os.environ", {"T3CODE_HOME": home}):
                return t3_interrupt.server_origin()

    def test_loopback_only(self):
        self.assertEqual(self.origin_for("http://127.0.0.1:3773"), "http://127.0.0.1:3773")
        with self.assertRaises(t3_interrupt.InterruptError):
            self.origin_for("http://buildbox.example:3773")


if __name__ == "__main__":
    unittest.main()
