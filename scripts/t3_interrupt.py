#!/usr/bin/env python3
"""pwc interrupt: stop the running turn of a T3 Code thread.

`t3 thread send` only queues a message for the next turn. This command does
what the Stop button in T3 Code does: it sends `run.interrupt` to the local T3
server. Messages that are already queued then run next.

See docs/t3-interrupt.md for the exit codes and for the T3 version and
endpoints that this relies on. Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

OK, FAILED, USAGE_ERROR, NOT_RUNNING, NOT_FOUND, UNCONFIRMED = 0, 1, 2, 3, 4, 5

PROTOCOL = "2"
# A queued run has not started, so it is not a turn that can be interrupted.
INTERRUPTIBLE = ("preparing", "starting", "running", "waiting")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
SCOPES = ("orchestration:read", "orchestration:operate")
TOKEN_TTL = "5m"


class InterruptError(Exception):
    def __init__(self, message: str, code: int = FAILED) -> None:
        super().__init__(message)
        self.code = code


def server_origin() -> str:
    """The origin of the running server. Refuses a host that is not loopback,
    because the token must not leave this machine."""
    home = Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3")
    path = home / "userdata" / "server-runtime.json"
    try:
        origin = json.loads(path.read_text())["origin"]
    except (OSError, ValueError, KeyError):
        raise InterruptError(f"T3 server is not running (cannot read {path})")
    if urllib.parse.urlsplit(origin).hostname not in LOOPBACK:
        raise InterruptError(f"refusing to use a non-loopback server: {origin}")
    return origin.rstrip("/")


def _t3(*args: str) -> str:
    try:
        proc = subprocess.run(["t3", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InterruptError(f"cannot run the t3 CLI: {exc}")
    if proc.returncode != 0:
        raise InterruptError(f"t3 {' '.join(args[:3])} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout


def issue_session() -> tuple[str, str]:
    """A short-lived local bearer session: (session id, token)."""
    args = ["auth", "session", "issue", "--json", "--ttl", TOKEN_TTL, "--label", "pwc interrupt"]
    for scope in SCOPES:
        args += ["--scope", scope]
    try:
        data = json.loads(_t3(*args))
        return data["sessionId"], data["token"]
    except (ValueError, KeyError):
        raise InterruptError("unexpected output from `t3 auth session issue`")


def revoke_session(session_id: str) -> None:
    try:
        _t3("auth", "session", "revoke", session_id)
    except InterruptError as exc:
        print(f"pwc interrupt: could not revoke the session (it expires after "
              f"{TOKEN_TTL}): {exc}", file=sys.stderr)


def _http(origin: str, path: str, token: str, *, method: str = "GET") -> Any:
    request = urllib.request.Request(origin + path, method=method, headers={
        "Authorization": f"Bearer {token}",
        "x-t3-orchestration-protocol": PROTOCOL,
    })
    # No proxy: the request carries a token and the server is on this machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise InterruptError("thread not found", NOT_FOUND)
        raise InterruptError(f"{method} {path.split('?')[0]} returned HTTP {exc.code}")
    except (OSError, ValueError) as exc:
        raise InterruptError(f"cannot reach the T3 server: {exc}")


def thread_runs(origin: str, token: str, thread_id: str) -> list[dict[str, Any]]:
    quoted = urllib.parse.quote(thread_id, safe="")
    data = _http(origin, f"/api/orchestration/threads/{quoted}/bounded", token)
    try:
        return list(data["projection"]["runs"])
    except (KeyError, TypeError):
        raise InterruptError("unexpected thread snapshot; the T3 API may have changed")


def active_run(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    live = [r for r in runs if r.get("status") in INTERRUPTIBLE]
    return max(live, key=lambda r: r.get("ordinal", 0)) if live else None


# ── Minimal WebSocket client (RFC 6455, loopback, text frames) ────────────────

class WebSocket:
    def __init__(self, origin: str, path: str, timeout: float = 15.0) -> None:
        parts = urllib.parse.urlsplit(origin)
        self.sock = socket.create_connection((parts.hostname, parts.port or 80), timeout)
        self.buffer = b""
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            f"GET {path} HTTP/1.1\r\nHost: {parts.netloc}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode())
        while b"\r\n\r\n" not in self.buffer:
            self._fill()
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0]
        if b" 101 " not in status + b" ":
            raise InterruptError(f"WebSocket upgrade refused: {status.decode(errors='replace')}")

    def _fill(self) -> None:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise InterruptError("the T3 server closed the connection")
        self.buffer += chunk

    def _read(self, count: int) -> bytes:
        while len(self.buffer) < count:
            self._fill()
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        length = len(payload)
        if length < 126:
            header = struct.pack("!BB", 0x80 | opcode, 0x80 | length)
        elif length < 65536:
            header = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, length)
        else:
            header = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, length)
        mask = os.urandom(4)
        self.sock.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, text: str) -> None:
        self._send_frame(0x1, text.encode())

    def receive(self) -> str:
        message = b""
        while True:
            first, second = self._read(2)
            opcode, length = first & 0x0F, second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read(8))[0]
            payload = self._read(length)
            if opcode == 0x8:
                raise InterruptError("the T3 server closed the connection")
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            message += payload
            if first & 0x80:
                return message.decode()

    def close(self) -> None:
        self.sock.close()


def dispatch(origin: str, token: str, command: dict[str, Any]) -> None:
    """Send one command over the server's WebSocket RPC and wait for its exit."""
    ticket = _http(origin, "/api/auth/websocket-ticket", token, method="POST").get("ticket")
    if not ticket:
        raise InterruptError("the server returned no WebSocket ticket")
    query = urllib.parse.urlencode({"wsTicket": ticket, "orchestrationProtocol": PROTOCOL})
    try:
        ws = WebSocket(origin, f"/ws?{query}")
        try:
            ws.send(json.dumps({"_tag": "Request", "id": "1", "headers": [],
                                "tag": "orchestration.dispatchCommand", "payload": command}))
            while True:
                data = json.loads(ws.receive())
                for item in data if isinstance(data, list) else [data]:
                    if item.get("_tag") == "Exit" and str(item.get("requestId")) == "1":
                        if item["exit"].get("_tag") == "Success":
                            return
                        raise InterruptError("T3 refused the interrupt: "
                                             f"{json.dumps(item['exit'])[:400]}")
                    if item.get("_tag") in ("Defect", "ClientProtocolError"):
                        raise InterruptError(f"T3 protocol error: {json.dumps(item)[:400]}")
        finally:
            ws.close()
    except (OSError, ValueError) as exc:
        raise InterruptError(f"WebSocket to the T3 server failed: {exc}")


# ── Command ──────────────────────────────────────────────────────────────────

def interrupt(origin: str, token: str, thread_id: str, *, reason: str | None,
              timeout: float) -> tuple[int, dict[str, Any]]:
    run = active_run(thread_runs(origin, token, thread_id))
    if run is None:
        return NOT_RUNNING, {"threadId": thread_id, "runId": None, "status": "no_active_run"}
    command = {"type": "run.interrupt", "commandId": str(uuid.uuid4()),
               "threadId": thread_id, "runId": run["id"]}
    if reason:
        command["reason"] = reason
    dispatch(origin, token, command)
    deadline = time.monotonic() + timeout
    while True:
        status = next((r.get("status") for r in thread_runs(origin, token, thread_id)
                       if r.get("id") == run["id"]), None)
        result = {"threadId": thread_id, "runId": run["id"], "status": status}
        if status is not None and status not in INTERRUPTIBLE:
            return OK, result
        if time.monotonic() >= deadline:
            result["status"] = "interrupt_requested"
            return UNCONFIRMED, result
        time.sleep(0.5)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pwc interrupt",
        description="Stop the running turn of a T3 Code thread. Queued messages then run.",
        epilog="exit codes: 0 stopped, 1 failed, 2 usage, 3 nothing was running, "
               "4 thread not found, 5 requested but not confirmed in time")
    parser.add_argument("thread", help="T3 thread id; the `t3:` prefix is accepted")
    parser.add_argument("--reason", help="text that T3 records with the interrupt")
    parser.add_argument("--timeout", type=float, default=30.0,
                        help="seconds to wait for the turn to stop (default 30)")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    thread_id = args.thread.removeprefix("t3:")
    if not thread_id:
        print("pwc interrupt: empty thread id", file=sys.stderr)
        return USAGE_ERROR
    try:
        origin = server_origin()
        session_id, token = issue_session()
        try:
            code, result = interrupt(origin, token, thread_id,
                                     reason=args.reason, timeout=args.timeout)
        finally:
            revoke_session(session_id)
    except InterruptError as exc:
        print(f"pwc interrupt: {exc}", file=sys.stderr)
        return exc.code
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
