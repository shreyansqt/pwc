#!/usr/bin/env python3
"""Test the hub against throwaway local D1 databases. Touches nothing remote.

Usage: hub/test_hub.py [--wrangler "npx wrangler"]

1. Fresh database: migrations alone, then conformance.py against `wrangler dev`.
2. Upgrade: a hand-built database from before task owners, with data in it, goes
   through baseline.py and `migrations apply`.
3. An unexpected schema makes baseline.py stop.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HUB = Path(__file__).resolve().parent
TOKEN = "local-test-token"
PORT = 8799
URL = f"http://127.0.0.1:{PORT}"


class Hub:
    def __init__(self, wrangler: str, root: Path):
        self.wrangler = wrangler
        self.root = root
        # A private copy of the config, so .dev.vars never lands in the source tree.
        for name in ("src", "migrations"):
            shutil.copytree(HUB / name, root / name)
        shutil.copy(HUB / "wrangler.jsonc", root)
        (root / ".dev.vars").write_text(f"PWC_TOKEN={TOKEN}\n")
        self.env = {**os.environ, "CI": "1", "WRANGLER_SEND_METRICS": "false",
                    "PATH": f"{HUB.parent / 'bin'}{os.pathsep}{os.environ['PATH']}"}

    def run(self, cmd: list[str], ok: bool = True) -> subprocess.CompletedProcess:
        done = subprocess.run(cmd, cwd=self.root, env=self.env, capture_output=True, text=True)
        if ok and done.returncode != 0:
            sys.exit(f"failed: {shlex.join(cmd)}\n{done.stdout}{done.stderr}")
        return done

    def d1(self, *args: str) -> subprocess.CompletedProcess:
        return self.run([*shlex.split(self.wrangler), "d1", *args, "--local"])

    def rows(self, sql: str) -> list[dict]:
        out = self.d1("execute", "pwc-hub", "--json", "--command", sql).stdout
        return json.loads(out)[-1]["results"]

    def apply(self) -> None:
        self.d1("migrations", "apply", "pwc-hub")

    def baseline(self, ok: bool = True) -> subprocess.CompletedProcess:
        return self.run([sys.executable, str(HUB / "baseline.py"), "--local",
                         "--wrangler", self.wrangler], ok=ok)

    def serve(self, then: list[str]) -> None:
        log = open(self.root / "dev.log", "w")
        server = subprocess.Popen(
            [*shlex.split(self.wrangler), "dev", "--ip", "127.0.0.1", "--port", str(PORT)],
            cwd=self.root, env=self.env, stdout=log, stderr=log, start_new_session=True)
        try:
            for _ in range(90):
                try:
                    urllib.request.urlopen(f"{URL}/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            else:
                sys.exit("wrangler dev did not start:\n" + (self.root / "dev.log").read_text())
            done = subprocess.run(then, env={**self.env, "PWC_HUB_TOKEN": TOKEN})
            if done.returncode != 0:
                sys.exit(f"failed: {shlex.join(then)}")
        finally:
            os.killpg(server.pid, signal.SIGTERM)
            server.wait(timeout=30)


def names(hub: Hub) -> list[str]:
    return [r["name"] for r in hub.rows("SELECT name FROM d1_migrations ORDER BY name")]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wrangler", default="npx wrangler")
    args = ap.parse_args()
    # An absolute path keeps working when the command runs in a temporary folder.
    words = shlex.split(args.wrangler)
    if os.sep in words[0]:
        words[0] = str(Path(words[0]).resolve())
    wrangler = shlex.join(words)
    all_migrations = sorted(p.name for p in (HUB / "migrations").glob("*.sql"))

    with tempfile.TemporaryDirectory(prefix="pwc-hub-test-") as tmp:
        print("== fresh database + conformance ==", flush=True)
        fresh = Hub(wrangler, Path(tmp) / "fresh")
        fresh.baseline()
        fresh.apply()
        assert names(fresh) == all_migrations, names(fresh)
        token = fresh.root / "token"
        token.write_text(TOKEN)
        fresh.serve([sys.executable, str(HUB / "conformance.py"), "--hub-url", URL,
                     "--token-file", str(token)])

        print("== upgrade from a hand-built schema ==", flush=True)
        old = Hub(wrangler, Path(tmp) / "old")
        for name in all_migrations[:3]:
            old.d1("execute", "pwc-hub", "--file", f"migrations/{name}")
        old.rows("INSERT INTO tasks (workspace, id, type, title, created_at, updated_at) "
                 "VALUES ('w', 'kept', 'local', 'Kept task', 'then', 'then')")
        old.baseline()
        assert names(old) == all_migrations[:3], names(old)
        old.apply()
        old.baseline()  # a second run changes nothing
        old.apply()
        assert names(old) == all_migrations, names(old)
        assert old.rows("SELECT id, title, owner FROM tasks") == [
            {"id": "kept", "title": "Kept task", "owner": None}]
        old.serve([sys.executable, str(HUB / "smoke.py"), "--url", URL])

        print("== unexpected schema ==", flush=True)
        odd = Hub(wrangler, Path(tmp) / "odd")
        odd.d1("execute", "pwc-hub", "--file", "migrations/0000_initial.sql")
        odd.rows("ALTER TABLE tasks ADD COLUMN surprise TEXT")
        done = odd.baseline(ok=False)
        assert done.returncode == 1 and "surprise" in done.stderr, done.stdout + done.stderr
        assert not odd.rows("SELECT name FROM sqlite_master WHERE name = 'd1_migrations'")

    print("hub tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
