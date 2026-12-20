"""Tests for scripts/t3_notify.py: status derivation, notify rule, signing, delivery."""
import hashlib
import hmac
import json
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import t3_notify as n  # noqa: E402

SCHEMA = """
CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT, project_id TEXT,
  title TEXT, deleted_at TEXT, archived_at TEXT, payload_json TEXT);
CREATE TABLE projection_projects (project_id TEXT, title TEXT, workspace_root TEXT);
CREATE TABLE orchestration_v2_projection_runs (run_id TEXT, thread_id TEXT, ordinal INT,
  status TEXT, payload_json TEXT);
CREATE TABLE orchestration_v2_projection_runtime_requests (thread_id TEXT, kind TEXT, status TEXT);
CREATE TABLE orchestration_v2_projection_messages (message_id TEXT, thread_id TEXT, role TEXT,
  streaming INT, updated_at TEXT, payload_json TEXT);
"""


def make_db(path):
    c = sqlite3.connect(path)
    c.executescript(SCHEMA)
    c.execute("INSERT INTO projection_projects VALUES ('p1','Proj','/work/proj')")
    c.execute("INSERT INTO orchestration_v2_projection_threads VALUES "
              "('t1','p1','My thread',NULL,NULL,?)",
              (json.dumps({"branch": "main", "providerInstanceId": "claudeAgent",
                           "modelSelection": {"model": "m"}, "lineage": {}}),))
    c.commit()
    return c


def set_run(c, status, ordinal=1, started=True):
    c.execute("DELETE FROM orchestration_v2_projection_runs WHERE ordinal=?", (ordinal,))
    c.execute("INSERT INTO orchestration_v2_projection_runs VALUES (?,?,?,?,?)",
              (f"r{ordinal}", "t1", ordinal, status,
               json.dumps({"startedAt": "2026-01-01T00:00:00Z"} if started else {})))
    c.commit()


def test_status_and_notify_rule(tmp_path):
    db = tmp_path / "s.sqlite"
    c = make_db(db)
    ro = n.connect_ro(db)
    assert n.snapshot(ro, False)["t1"].status == "idle"
    set_run(c, "running")
    assert n.snapshot(ro, False)["t1"].status == "running"
    c.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES "
              "('t1','user_input','pending')")
    c.commit()
    assert n.snapshot(ro, False)["t1"].status == "needs-input"
    c.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='resolved'")
    set_run(c, "failed")
    assert n.snapshot(ro, False)["t1"].status == "error"
    set_run(c, "cancelled")
    assert n.snapshot(ro, False)["t1"].status == "interrupted"
    set_run(c, "cancelled", started=False)  # cancelled before it started: ignored
    assert n.snapshot(ro, False)["t1"].status == "idle"

    assert n.should_notify("running", "completed")
    assert n.should_notify("running", "needs-input")
    assert n.should_notify("needs-input", "error")
    assert not n.should_notify("needs-input", "running")
    assert not n.should_notify("completed", "running")
    assert not n.should_notify("completed", "idle")
    assert not n.should_notify(None, "completed")


def test_subagents_skipped(tmp_path):
    db = tmp_path / "s.sqlite"
    c = make_db(db)
    c.execute("UPDATE orchestration_v2_projection_threads SET payload_json=?",
              (json.dumps({"lineage": {"relationshipToParent": "subagent",
                                       "parentThreadId": "x"}}),))
    c.commit()
    ro = n.connect_ro(db)
    assert "t1" not in n.snapshot(ro, False)
    assert "t1" in n.snapshot(ro, True)


class _Recv(BaseHTTPRequestHandler):
    got = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Recv.got.append((dict(self.headers), body))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass


def test_end_to_end_signed_delivery(tmp_path):
    db = tmp_path / "s.sqlite"
    c = make_db(db)
    set_run(c, "running")
    c.execute("INSERT INTO orchestration_v2_projection_messages VALUES "
              "('m1','t1','assistant',0,'2026-01-01T00:00:00Z',?)",
              (json.dumps({"text": "All done. " * 100}),))
    c.commit()
    srv = HTTPServer(("127.0.0.1", 0), _Recv)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = n.Config(db_path=db, state_dir=tmp_path / "state", snippet_chars=50,
                   targets=[n.Target(url=f"http://127.0.0.1:{srv.server_port}/hook",
                                     secret="s3cret", bearer="tok")])
    ro = n.connect_ro(db)
    known, events = n.poll(cfg, ro, {}, "env")
    assert events == [] and known == {"t1": "running"}
    set_run(c, "completed")
    known, events = n.poll(cfg, ro, known, "env")
    assert len(events) == 1
    ev = events[0]
    assert (ev["previous_status"], ev["status"]) == ("running", "completed")
    assert ev["thread"]["title"] == "My thread"
    assert ev["thread"]["workdir"] == "/work/proj"
    assert len(ev["last_assistant_message"]["text"]) == 50
    assert ev["last_assistant_message"]["truncated"] is True
    n.deliver(cfg.targets[0], ev, cfg.state_dir)
    srv.shutdown()
    headers, body = _Recv.got[0]
    assert headers["Authorization"] == "Bearer tok"
    ts = headers["X-T3-Notify-Signature"].split(",")[0].removeprefix("t=")
    expect = f"t={ts},v1=" + hmac.new(b"s3cret", ts.encode() + b"." + body,
                                      hashlib.sha256).hexdigest()
    assert headers["X-T3-Notify-Signature"] == expect
    assert headers["Content-Type"] == "application/json"
    assert json.loads(body)["id"] == ev["id"]


def test_secret_file_is_trimmed_and_not_leaked(tmp_path, capsys):
    sf = tmp_path / "webhook.secret"
    sf.write_text("topsecret\n")
    sf.chmod(0o600)
    cfgf = tmp_path / "config.json"
    cfgf.write_text(json.dumps({"targets": [
        {"url": "https://example.com/h", "secretFile": str(sf)}]}))
    cfgf.chmod(0o600)
    cfg = n.load_config(cfgf)
    assert cfg.targets[0].secret == "topsecret"
    assert cfg.targets[0].signature_header == "X-T3-Notify-Signature"
    n.cmd_status(cfg)
    out = capsys.readouterr()
    assert "topsecret" not in out.out + out.err


def test_missing_secret_file_fails_without_value(tmp_path):
    import pytest
    cfgf = tmp_path / "config.json"
    cfgf.write_text(json.dumps({"targets": [
        {"url": "https://example.com/h", "secretFile": str(tmp_path / "nope")}]}))
    with pytest.raises(SystemExit):
        n.load_config(cfgf)
