#!/usr/bin/env python3
"""Adopt an existing hub database into Wrangler's migration tracking.

A database that was built by hand has the tables but no `d1_migrations` records,
so `wrangler d1 migrations apply` would run every ALTER again and fail. This
script reads the real columns and records the migrations the database already
has. It never changes a hub table.

Run it before every `migrations apply`. It does nothing for an empty database or
for a database that already has migration records. It stops with an error when
the tables do not match any known state.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys

BASE = {
    "tasks": "workspace id type title status priority notes parked parked_reason "
             "archived_at session_id harness model runhost workdir inline "
             "created_at updated_at last_event_at",
    "task_aliases": "workspace alias task_id created_at",
    "task_refs": "id workspace task_id kind ref_type value label created_at",
    "events": "id workspace task_id at source kind detail",
    "task_sessions": "workspace task_id session_id harness model started_at",
}
FIRST = "0000_initial.sql"
# Migrations that may have been applied by hand, and the column each one adds.
BY_HAND = {
    "0001_snoozed_until.sql": ("tasks", "snoozed_until"),
    "0002_task_sessions_cwd.sql": ("task_sessions", "cwd"),
    "0003_task_owner.sql": ("tasks", "owner"),
}


def detect(columns: dict[str, set[str]]) -> list[str]:
    """Return the migrations an untracked database already has, [] if it is empty.

    Raises ValueError for any other state."""
    present = [t for t in BASE if columns.get(t)]
    if not present:
        return []
    problems = [f"missing table {t}" for t in BASE if t not in present]
    applied = [FIRST]
    for table in present:
        base = set(BASE[table].split())
        optional = {column for t, column in BY_HAND.values() if t == table}
        missing = base - columns[table]
        unknown = columns[table] - base - optional
        if missing:
            problems.append(f"{table}: missing columns {sorted(missing)}")
        if unknown:
            problems.append(f"{table}: unknown columns {sorted(unknown)}")
    if problems:
        raise ValueError("; ".join(problems))
    applied += [name for name, (t, c) in BY_HAND.items() if c in columns[t]]
    return applied


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--database", default="pwc-hub")
    ap.add_argument("--wrangler", default="wrangler", help="command that runs wrangler")
    ap.add_argument("--config", help="wrangler config file")
    where = ap.add_mutually_exclusive_group(required=True)
    where.add_argument("--remote", action="store_true")
    where.add_argument("--local", action="store_true")
    ap.add_argument("--persist-to", help="local database folder (with --local)")
    args = ap.parse_args()

    def query(sql: str) -> list[dict]:
        cmd = [*shlex.split(args.wrangler), "d1", "execute", args.database,
               "--remote" if args.remote else "--local", "--json", "--command", sql]
        if args.config:
            cmd += ["--config", args.config]
        if args.persist_to:
            cmd += ["--persist-to", args.persist_to]
        run = subprocess.run(cmd, capture_output=True, text=True)
        if run.returncode != 0:
            sys.exit(f"baseline: wrangler failed:\n{run.stdout}{run.stderr}")
        return json.loads(run.stdout)[-1]["results"]

    tables = {r["name"] for r in query("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "d1_migrations" in tables and query("SELECT name FROM d1_migrations LIMIT 1"):
        print("baseline: this database already tracks migrations; nothing to do")
        return 0
    columns = {t: {r["name"] for r in query(f"PRAGMA table_info({t})")}
               for t in BASE if t in tables}
    try:
        applied = detect(columns)
    except ValueError as error:
        print(f"baseline: unexpected schema, nothing was changed: {error}", file=sys.stderr)
        return 1
    if not applied:
        print("baseline: empty database; `migrations apply` will build it")
        return 0
    # Same table definition as Wrangler's. One INSERT, so the record is all or nothing.
    query("CREATE TABLE IF NOT EXISTS d1_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, "
          "name TEXT UNIQUE, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)")
    values = ", ".join(f"('{name}')" for name in applied)
    query(f"INSERT INTO d1_migrations (name) VALUES {values}")
    print(f"baseline: recorded as already applied: {', '.join(applied)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
