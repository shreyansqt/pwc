#!/usr/bin/env python3
"""t3-notify: send a webhook when a T3 Code thread stops running.

T3 Code (the `t3` binary) has no hook or webhook of its own, and the binary is
a closed download we do not patch. This watcher sits next to it. It reads T3's
local state database (read-only) a few times a second, derives one status per
thread, and POSTs a JSON event to every configured URL when a thread leaves
`running`. A coordinator then learns about a finished or paused worker at once
and does not need to poll.

Statuses:
  idle         the thread has no run yet
  running      a run is queued, starting or running
  needs-input  a run waits for an answer or an approval
  completed    the last run finished normally
  error        the last run failed
  interrupted  the last run was stopped or cancelled

A webhook fires when the previous status is `running` or `needs-input` and the
new status is a different status that is not `running`. The event names both
statuses.

Commands:
  run     watch forever (what the launchd service does)
  once    take one snapshot, print the events that would fire, send nothing
  test    send one synthetic event to every target, and report each answer
  status  print the config in use (secrets hidden) and the thread count
  whitelist list | add <thread_id> [--note TEXT] | remove <thread_id>
          manage the thread whitelist (see below)

Whitelist: if the whitelist file exists, only the thread IDs in it can fire a
webhook (default deny). Events of any other thread are dropped and logged as
`ignored non-whitelisted thread <id>`. If the file does not exist, every thread
fires, as before. The daemon re-reads the file on every poll, so `whitelist add`
works at once and needs no restart. Default file:
~/.config/t3-notify/whitelist.txt (one thread ID per line, `#` starts a comment).
`test` events are not filtered.

Signature: header X-T3-Notify-Signature (name configurable) holds
`t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<raw body>">`, like Stripe.
A secret can come from a file (`secretFile`), so it never sits in the config.

Config: JSON file, default ~/.config/t3-notify/config.json (override with
--config or T3_NOTIFY_CONFIG). It holds secrets, so keep it outside git, mode
600. See docs/t3-notify.md for every key. Environment variables
T3_NOTIFY_URL, T3_NOTIFY_SECRET and T3_NOTIFY_BEARER define one target without
a file.

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import signal
import socket
import sqlite3
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EVENT_NAME = "t3.thread.status_changed"
SCHEMA_VERSION = 1

ACTIVE_RUN = ("queued", "preparing", "starting", "running")
WAITING_RUN = ("waiting",)
TERMINAL_MAP = {
    "completed": "completed",
    "failed": "error",
    "interrupted": "interrupted",
    "cancelled": "interrupted",
}
ALL_STATUSES = ("idle", "running", "needs-input", "completed", "error", "interrupted")
LEAVING = ("running", "needs-input")

# Seconds to wait before attempt 2, 3, 4 after a failed delivery.
RETRY_DELAYS = (2, 10, 30)

DEFAULT_CONFIG = Path.home() / ".config" / "t3-notify" / "config.json"
DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "t3-notify"
DEFAULT_WHITELIST = Path.home() / ".config" / "t3-notify" / "whitelist.txt"


def log(msg: str) -> None:
    print(f"{dt.datetime.now().isoformat(timespec='seconds')} t3-notify: {msg}",
          file=sys.stderr, flush=True)


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

@dataclass
class Target:
    url: str
    secret: str | None = None
    bearer: str | None = None
    signature_header: str = "X-T3-Notify-Signature"
    # None = every notifying transition; else only these new statuses.
    statuses: tuple[str, ...] | None = None
    timeout: float = 10.0

    @property
    def label(self) -> str:
        p = urllib.parse.urlsplit(self.url)
        return f"{p.scheme}://{p.netloc}{p.path[:24]}"


@dataclass
class Config:
    targets: list[Target] = field(default_factory=list)
    db_path: Path = Path.home() / ".t3" / "userdata" / "statev2.sqlite"
    env_id_path: Path = Path.home() / ".t3" / "userdata" / "environment-id"
    state_dir: Path = DEFAULT_STATE_DIR
    interval: float = 2.0
    snippet_chars: int = 600
    include_subagents: bool = False
    link_base: str = "https://app.t3.codes/threads"
    # None = no whitelist (every thread fires). A path = default deny when the
    # file exists. load_config sets it; a bare Config() has no whitelist.
    whitelist_path: Path | None = None


def _parse_statuses(raw: Any, where: str) -> tuple[str, ...] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = [s.strip() for s in raw.split(",") if s.strip()]
    bad = [s for s in raw if s not in ALL_STATUSES]
    if bad:
        raise SystemExit(f"t3-notify: {where}: unknown status {bad}; "
                         f"use {', '.join(ALL_STATUSES)}")
    return tuple(raw)


def read_secret_file(path: str, where: str) -> str:
    """Read a secret from a file; trim trailing whitespace. Never logs the value."""
    p = Path(os.path.expanduser(path))
    try:
        mode = p.stat().st_mode
        value = p.read_text().strip()
    except OSError as exc:
        raise SystemExit(f"t3-notify: {where}: cannot read {p}: {exc.strerror}")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        log(f"warning: {p} is readable by other users; run chmod 600")
    if not value:
        raise SystemExit(f"t3-notify: {where}: {p} is empty")
    return value


def _secret_from(t: dict[str, Any], key: str, where: str) -> str | None:
    """Value of `key`, or the content of `<key>File` / `<key>_file`."""
    file_ref = t.get(f"{key}File") or t.get(f"{key}_file")
    if file_ref:
        return read_secret_file(file_ref, f"{where}.{key}File")
    return t.get(key) or None


def load_config(path: str | os.PathLike[str] | None) -> Config:
    cfg = Config()
    cfg_path = Path(path or os.environ.get("T3_NOTIFY_CONFIG") or DEFAULT_CONFIG)
    data: dict[str, Any] = {}
    if cfg_path.exists():
        mode = cfg_path.stat().st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            log(f"warning: {cfg_path} is readable by other users; run chmod 600")
        try:
            data = json.loads(cfg_path.read_text())
        except ValueError as exc:
            raise SystemExit(f"t3-notify: {cfg_path} is not valid JSON: {exc}")
    elif path:
        raise SystemExit(f"t3-notify: config file not found: {cfg_path}")

    for key in ("interval", "snippet_chars", "include_subagents", "link_base"):
        if key in data:
            setattr(cfg, key, data[key])
    for key in ("db_path", "env_id_path", "state_dir"):
        if key in data:
            setattr(cfg, key, Path(os.path.expanduser(data[key])))
    cfg.whitelist_path = Path(os.path.expanduser(
        os.environ.get("T3_NOTIFY_WHITELIST") or data.get("whitelist_path")
        or DEFAULT_WHITELIST))

    for i, t in enumerate(data.get("targets", [])):
        if not isinstance(t, dict) or not t.get("url"):
            raise SystemExit(f"t3-notify: targets[{i}] needs a url")
        cfg.targets.append(Target(
            url=t["url"],
            secret=_secret_from(t, "secret", f"targets[{i}]"),
            bearer=_secret_from(t, "bearer", f"targets[{i}]"),
            signature_header=t.get("signatureHeader") or t.get("signature_header")
            or "X-T3-Notify-Signature",
            statuses=_parse_statuses(t.get("statuses"), f"targets[{i}].statuses"),
            timeout=float(t.get("timeout", 10)),
        ))

    env_url = os.environ.get("T3_NOTIFY_URL")
    if env_url:
        cfg.targets.append(Target(
            url=env_url,
            secret=(read_secret_file(os.environ["T3_NOTIFY_SECRET_FILE"],
                                     "T3_NOTIFY_SECRET_FILE")
                    if os.environ.get("T3_NOTIFY_SECRET_FILE")
                    else os.environ.get("T3_NOTIFY_SECRET") or None),
            bearer=os.environ.get("T3_NOTIFY_BEARER") or None,
            statuses=_parse_statuses(os.environ.get("T3_NOTIFY_STATUSES"),
                                     "T3_NOTIFY_STATUSES"),
        ))

    for t in cfg.targets:
        p = urllib.parse.urlsplit(t.url)
        if p.scheme not in ("http", "https") or not p.netloc:
            raise SystemExit(f"t3-notify: target url must be http(s): {t.label}")
        loopback = p.hostname in ("localhost", "127.0.0.1", "::1")
        if p.scheme == "http" and not loopback and (t.secret or t.bearer):
            log(f"warning: {t.label} sends a secret over plain http")
    return cfg


# --------------------------------------------------------------------------
# Reading T3 state
# --------------------------------------------------------------------------

@dataclass
class ThreadView:
    thread_id: str
    status: str
    title: str
    project_id: str
    project_title: str
    project_root: str
    worktree_path: str | None
    branch: str | None
    provider: str | None
    model: str | None
    parent_thread_id: str | None
    run_id: str | None
    pending_kinds: list[str]


def connect_ro(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{urllib.parse.quote(str(db_path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def snapshot(conn: sqlite3.Connection, include_subagents: bool) -> dict[str, ThreadView]:
    """One status per live thread. Reads only; never writes."""
    threads = conn.execute(
        """
        SELECT t.thread_id, t.project_id, t.title, t.payload_json,
               p.title AS project_title, p.workspace_root
        FROM orchestration_v2_projection_threads t
        LEFT JOIN projection_projects p ON p.project_id = t.project_id
        WHERE t.deleted_at IS NULL AND t.archived_at IS NULL
        """).fetchall()

    active: dict[str, str] = {}
    for r in conn.execute(
            f"SELECT thread_id, status, run_id FROM orchestration_v2_projection_runs "
            f"WHERE status IN ({','.join('?' * (len(ACTIVE_RUN) + len(WAITING_RUN)))}) "
            f"ORDER BY ordinal", ACTIVE_RUN + WAITING_RUN):
        active[r["thread_id"]] = r["status"]

    latest: dict[str, tuple[str, str]] = {}
    for r in conn.execute(
            """
            SELECT r.thread_id, r.status, r.run_id
            FROM orchestration_v2_projection_runs r
            JOIN (SELECT thread_id, MAX(ordinal) AS mo
                  FROM orchestration_v2_projection_runs
                  WHERE NOT (status = 'cancelled'
                             AND json_extract(payload_json, '$.startedAt') IS NULL)
                  GROUP BY thread_id) m
              ON m.thread_id = r.thread_id AND m.mo = r.ordinal
            """):
        latest[r["thread_id"]] = (r["status"], r["run_id"])

    pending: dict[str, list[str]] = {}
    for r in conn.execute(
            "SELECT thread_id, kind FROM orchestration_v2_projection_runtime_requests "
            "WHERE status = 'pending'"):
        pending.setdefault(r["thread_id"], []).append(r["kind"])

    out: dict[str, ThreadView] = {}
    for t in threads:
        payload = _loads(t["payload_json"])
        lineage = payload.get("lineage") or {}
        if not include_subagents and lineage.get("relationshipToParent") == "subagent":
            continue
        tid = t["thread_id"]
        run_id = None
        if tid in active:
            status = ("needs-input"
                      if tid in pending or active[tid] in WAITING_RUN else "running")
        elif tid in pending:
            status = "needs-input"
        elif tid in latest:
            status = TERMINAL_MAP.get(latest[tid][0], "idle")
            run_id = latest[tid][1]
        else:
            status = "idle"
        sel = payload.get("modelSelection") or {}
        out[tid] = ThreadView(
            thread_id=tid, status=status, title=t["title"],
            project_id=t["project_id"], project_title=t["project_title"] or "",
            project_root=t["workspace_root"] or "",
            worktree_path=payload.get("worktreePath"),
            branch=payload.get("branch"),
            provider=payload.get("providerInstanceId"),
            model=sel.get("model"),
            parent_thread_id=lineage.get("parentThreadId"),
            run_id=run_id or (latest.get(tid) or (None, None))[1],
            pending_kinds=pending.get(tid, []),
        )
    return out


def last_assistant_message(conn: sqlite3.Connection, thread_id: str,
                           limit: int) -> dict[str, Any] | None:
    if limit <= 0:
        return None
    row = conn.execute(
        """
        SELECT updated_at, json_extract(payload_json, '$.text') AS text
        FROM orchestration_v2_projection_messages
        WHERE thread_id = ? AND role = 'assistant' AND streaming = 0
          AND COALESCE(json_extract(payload_json, '$.text'), '') <> ''
        ORDER BY updated_at DESC, message_id DESC LIMIT 1
        """, (thread_id,)).fetchone()
    if not row:
        return None
    text = row["text"].strip()
    return {"text": text[:limit], "truncated": len(text) > limit,
            "at": row["updated_at"]}


def _loads(raw: str | None) -> dict[str, Any]:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


# --------------------------------------------------------------------------
# Events and delivery
# --------------------------------------------------------------------------

def read_env_id(path: Path) -> str | None:
    try:
        return path.read_text().strip() or None
    except OSError:
        return None


def build_event(cfg: Config, conn: sqlite3.Connection, view: ThreadView,
                previous: str, env_id: str | None) -> dict[str, Any]:
    link = None
    if env_id:
        link = f"{cfg.link_base}/{env_id}/{urllib.parse.quote(view.thread_id, safe='')}"
    return {
        "event": EVENT_NAME,
        "schema": SCHEMA_VERSION,
        "id": str(uuid.uuid4()),
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
        "host": socket.gethostname(),
        "previous_status": previous,
        "status": view.status,
        "thread": {
            "id": view.thread_id,
            "title": view.title,
            "link": link,
            "parent_thread_id": view.parent_thread_id,
            "provider": view.provider,
            "model": view.model,
            "branch": view.branch,
            "workdir": view.worktree_path or view.project_root,
            "project": {"id": view.project_id, "title": view.project_title,
                        "root": view.project_root},
        },
        "run_id": view.run_id,
        "pending_requests": view.pending_kinds,
        "last_assistant_message": last_assistant_message(
            conn, view.thread_id, cfg.snippet_chars),
    }


def sign(secret: str, timestamp: str, body: bytes) -> str:
    """Stripe-style header value: t=<unix seconds>,v1=<hex HMAC-SHA256 of "t.body">."""
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def encode_event(event: dict[str, Any]) -> bytes:
    return json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode()


def post_once(target: Target, event: dict[str, Any] | None = None,
              body: bytes | None = None) -> tuple[bool, bool, str]:
    """(ok, retryable, detail). One HTTP attempt. Sends `body` as is, else the event."""
    if body is None:
        assert event is not None
        body = encode_event(event)
    ts = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "t3-notify/1",
    }
    if event:
        headers["X-T3-Event"] = event["event"]
        headers["X-T3-Delivery"] = event["id"]
    if target.secret:
        headers[target.signature_header] = sign(target.secret, ts, body)
    if target.bearer:
        headers["Authorization"] = f"Bearer {target.bearer}"
    req = urllib.request.Request(target.url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=target.timeout) as resp:
            return 200 <= resp.status < 300, False, f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        retry = exc.code >= 500 or exc.code in (408, 429)
        return False, retry, f"HTTP {exc.code}"
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return False, True, f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"


def deliver(target: Target, event: dict[str, Any], state_dir: Path) -> None:
    attempt = 0
    while True:
        attempt += 1
        ok, retryable, detail = post_once(target, event)
        if ok:
            log(f"delivered {event['thread']['id']} {event['previous_status']}->"
                f"{event['status']} to {target.label} ({detail}, attempt {attempt})")
            return
        if not retryable or attempt > len(RETRY_DELAYS):
            log(f"FAILED {event['id']} to {target.label}: {detail} "
                f"after {attempt} attempt(s); saved to failed.jsonl")
            _dead_letter(state_dir, target, event, detail)
            return
        time.sleep(RETRY_DELAYS[attempt - 1])


def _dead_letter(state_dir: Path, target: Target, event: dict[str, Any],
                 detail: str) -> None:
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        with open(state_dir / "failed.jsonl", "a") as fh:
            fh.write(json.dumps({"target": target.label, "error": detail,
                                 "event": event}) + "\n")
    except OSError as exc:
        log(f"could not write failed.jsonl: {exc}")


def wanted(target: Target, event: dict[str, Any]) -> bool:
    return target.statuses is None or event["status"] in target.statuses


# --------------------------------------------------------------------------
# Whitelist
# --------------------------------------------------------------------------

def normalize_thread_id(ident: str) -> str:
    """The T3 thread ID without PWC's `t3:` session prefix, as T3 stores it."""
    ident = ident.strip()
    while ident.startswith("t3:"):
        ident = ident[3:]
    return ident


def _parse_whitelist(text: str) -> dict[str, str]:
    """Map thread ID -> note. One ID per line; `#` starts a note or a comment."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        ident, _, note = line.partition("#")
        ident = normalize_thread_id(ident)
        if ident:
            out[ident] = note.strip() or out.get(ident, "")
    return out


def load_whitelist(path: Path | None) -> dict[str, str] | None:
    """None = no whitelist (file absent): every thread fires.
    A dict = default deny: only these thread IDs fire. An empty dict denies all.
    A file that exists but cannot be read also denies all (fail closed)."""
    if path is None:
        return None
    try:
        return _parse_whitelist(path.read_text())
    except FileNotFoundError:
        return None
    except OSError as exc:
        log(f"cannot read whitelist {path}: {exc.strerror}; denying all threads")
        return {}


def _write_whitelist(path: Path, entries: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# t3-notify whitelist: only these thread IDs fire a webhook.",
             "# One ID per line. Text after # is a note."]
    lines += [f"{ident}  # {note}" if note else ident for ident, note in entries.items()]
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n")
    os.replace(tmp, path)


def register_thread(thread_id: str, note: str = "") -> str:
    """Add a thread to the configured whitelist. Returns "added", "present" or
    "no-whitelist". It never creates a missing file: that would switch the
    whitelist on and silence every other thread. Raises OSError if the file
    cannot be read or written, so a write never replaces unread entries."""
    path = load_config(None).whitelist_path or DEFAULT_WHITELIST
    try:
        entries = _parse_whitelist(path.read_text())
    except FileNotFoundError:
        return "no-whitelist"
    ident = normalize_thread_id(thread_id)
    if ident in entries:
        return "present"
    entries[ident] = " ".join(note.replace("#", "").split())
    _write_whitelist(path, entries)
    return "added"


def cmd_whitelist(cfg: Config, rest: list[str], note: str | None) -> int:
    path = cfg.whitelist_path or DEFAULT_WHITELIST
    action = rest[0] if rest else "list"
    ids = rest[1:]
    entries = load_whitelist(path)
    if action == "list":
        if entries is None:
            print(f"no whitelist file ({path}): every thread fires webhooks")
            return 0
        print(f"whitelist {path}: {len(entries)} thread(s); all others are ignored")
        for ident, n_ in entries.items():
            print(f"{ident}  # {n_}" if n_ else ident)
        return 0
    if action not in ("add", "remove") or len(ids) != 1:
        print("usage: whitelist list | add <thread_id> [--note TEXT] | remove <thread_id>",
              file=sys.stderr)
        return 2
    ident = normalize_thread_id(ids[0])
    if not ident or any(c in ident for c in "#\n\r") or ids[0] != ids[0].strip():
        print("invalid thread ID", file=sys.stderr)
        return 2
    entries = dict(entries or {})
    if action == "add":
        if ident in entries and not note:
            print(f"already whitelisted: {ident}")
            return 0
        entries[ident] = note.replace("\n", " ").replace("#", "") if note else entries.get(ident, "")
        _write_whitelist(path, entries)
        print(f"added {ident} ({len(entries)} thread(s) in {path})")
        return 0
    if ident not in entries:
        print(f"not in whitelist: {ident}")
        return 1
    del entries[ident]
    _write_whitelist(path, entries)
    print(f"removed {ident} ({len(entries)} thread(s) left in {path})")
    return 0


# --------------------------------------------------------------------------
# Watch loop
# --------------------------------------------------------------------------

def should_notify(previous: str | None, new: str) -> bool:
    return previous in LEAVING and new != previous and new != "running"


def load_state(state_dir: Path) -> dict[str, str] | None:
    try:
        data = json.loads((state_dir / "state.json").read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save_state(state_dir: Path, statuses: dict[str, str]) -> None:
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        tmp = state_dir / "state.json.tmp"
        tmp.write_text(json.dumps(statuses))
        os.replace(tmp, state_dir / "state.json")
    except OSError as exc:
        log(f"could not save state: {exc}")


def poll(cfg: Config, conn: sqlite3.Connection, known: dict[str, str],
         env_id: str | None) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Compare a fresh snapshot with `known`. Return (new known, events)."""
    views = snapshot(conn, cfg.include_subagents)
    allowed = load_whitelist(cfg.whitelist_path)  # re-read on every poll
    events: list[dict[str, Any]] = []
    for tid, view in views.items():
        prev = known.get(tid)
        if prev is not None and should_notify(prev, view.status):
            if allowed is not None and tid not in allowed:
                log(f"ignored non-whitelisted thread {tid} ({prev} -> {view.status})")
                continue
            events.append(build_event(cfg, conn, view, prev, env_id))
    return {tid: v.status for tid, v in views.items()}, events


def dispatch(cfg: Config, events: list[dict[str, Any]],
             threads: list[threading.Thread]) -> None:
    for ev in events:
        for target in cfg.targets:
            if not wanted(target, ev):
                continue
            th = threading.Thread(target=deliver, args=(target, ev, cfg.state_dir),
                                  daemon=False)
            th.start()
            threads.append(th)
    threads[:] = [t for t in threads if t.is_alive()]


def cmd_run(cfg: Config) -> int:
    if not cfg.targets:
        log("no targets configured: events are logged only. "
            f"Create {DEFAULT_CONFIG} (see docs/t3-notify.md).")
    if not cfg.db_path.exists():
        log(f"T3 database not found: {cfg.db_path}")
        return 1
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    env_id = read_env_id(cfg.env_id_path)
    conn = connect_ro(cfg.db_path)
    saved = load_state(cfg.state_dir)
    known: dict[str, str] = saved or {}
    if saved is None:
        known, _ = poll(cfg, conn, {}, env_id)  # first start: baseline, no events
        save_state(cfg.state_dir, known)
        log(f"baseline taken for {len(known)} threads")
    wl = load_whitelist(cfg.whitelist_path)
    log(f"watching {cfg.db_path} every {cfg.interval}s; "
        f"{len(cfg.targets)} target(s); whitelist "
        + ("off" if wl is None else f"on ({len(wl)} thread(s), {cfg.whitelist_path})"))

    inflight: list[threading.Thread] = []
    errors = 0
    while not stop.is_set():
        try:
            new_known, events = poll(cfg, conn, known, env_id)
            errors = 0
        except sqlite3.Error as exc:
            errors += 1
            if errors in (1, 10, 100):
                log(f"database read failed ({errors}x): {exc}")
            stop.wait(min(30.0, cfg.interval * errors))
            continue
        for ev in events:
            log(f"{ev['thread']['id']} {ev['previous_status']} -> {ev['status']}: "
                f"{ev['thread']['title'][:60]}")
        dispatch(cfg, events, inflight)
        if new_known != known:
            known = new_known
            save_state(cfg.state_dir, known)
        stop.wait(cfg.interval)

    log("stopping; waiting for deliveries in flight")
    for th in inflight:
        th.join(timeout=15)
    return 0


def cmd_once(cfg: Config) -> int:
    conn = connect_ro(cfg.db_path)
    views = snapshot(conn, cfg.include_subagents)
    counts: dict[str, int] = {}
    for v in views.values():
        counts[v.status] = counts.get(v.status, 0) + 1
    print(json.dumps({"threads": len(views), "by_status": counts}, indent=2))
    saved = load_state(cfg.state_dir)
    if saved is None:
        print("no saved state yet: the first `run` takes a silent baseline")
        return 0
    known, events = poll(cfg, conn, saved, read_env_id(cfg.env_id_path))
    del known
    print(f"{len(events)} event(s) would fire since the last saved state")
    for ev in events:
        print(json.dumps(ev, indent=2, ensure_ascii=False))
    return 0


def cmd_test(cfg: Config, raw_body: str | None = None) -> int:
    if not cfg.targets:
        print("no targets configured")
        return 1
    if raw_body is not None:
        body = raw_body.encode()
        bad = 0
        for t in cfg.targets:
            ok, _, detail = post_once(t, body=body)
            print(f"{'ok  ' if ok else 'FAIL'} {t.label}: {detail}")
            bad += 0 if ok else 1
        return 1 if bad else 0
    ev = {
        "event": EVENT_NAME, "schema": SCHEMA_VERSION, "id": str(uuid.uuid4()),
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
        "host": socket.gethostname(), "test": True,
        "previous_status": "running", "status": "completed",
        "thread": {"id": "test:thread", "title": "t3-notify test event", "link": None,
                   "parent_thread_id": None, "provider": None, "model": None,
                   "branch": None, "workdir": str(Path.home()),
                   "project": {"id": "test", "title": "test", "root": str(Path.home())}},
        "run_id": None, "pending_requests": [],
        "last_assistant_message": {"text": "This is a test event.",
                                   "truncated": False, "at": None},
    }
    bad = 0
    for t in cfg.targets:
        ok, _, detail = post_once(t, ev)
        print(f"{'ok  ' if ok else 'FAIL'} {t.label}: {detail}")
        bad += 0 if ok else 1
    return 1 if bad else 0


def cmd_status(cfg: Config) -> int:
    wl = load_whitelist(cfg.whitelist_path)
    info = {
        "db": str(cfg.db_path), "db_exists": cfg.db_path.exists(),
        "interval": cfg.interval, "snippet_chars": cfg.snippet_chars,
        "include_subagents": cfg.include_subagents, "state_dir": str(cfg.state_dir),
        "whitelist_path": str(cfg.whitelist_path) if cfg.whitelist_path else None,
        "whitelist": ("off (every thread fires)" if wl is None
                      else f"on ({len(wl)} thread(s))"),
        "targets": [{"url": t.label, "secret": bool(t.secret), "signature_header": t.signature_header,
                     "bearer": bool(t.bearer),
                     "statuses": list(t.statuses) if t.statuses else "all"}
                    for t in cfg.targets],
    }
    print(json.dumps(info, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="t3-notify", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("run", "once", "test", "status", "whitelist"))
    ap.add_argument("rest", nargs="*", help="whitelist only: list | add ID | remove ID")
    ap.add_argument("--note", help="whitelist add only: a note saved next to the ID")
    ap.add_argument("--config", help=f"config file (default {DEFAULT_CONFIG})")
    ap.add_argument("--body", help="test only: send this exact JSON text instead of "
                                   "the synthetic event")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    if args.command == "test":
        return cmd_test(cfg, args.body)
    if args.command == "whitelist":
        return cmd_whitelist(cfg, args.rest, args.note)
    return {"run": cmd_run, "once": cmd_once, "status": cmd_status}[args.command](cfg)


if __name__ == "__main__":
    sys.exit(main())
