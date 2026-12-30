#!/usr/bin/env python3
"""Per-workspace sources config — what /find-work scans and how.

Different workspaces draw work from different places (one is Jira + GitHub + Slack,
another is just local notes), so the set of sources and their query parameters live
per-workspace in <workspace>/.pwc/sources.json — not hardcoded in the skill. This
script is the single read/write/validate path to that file; /find-work reads it,
/setup-workspace writes it.

Config shape (JSON):
  {
    "sources": {
      "jira":   {"enabled": true,  "project": "ABC",
                 "jql": "assignee = currentUser() AND statusCategory != Done",
                 "id_convention": "jira-key"},
      "github": {"enabled": true,  "org": "taxit-tech",
                 "watch": ["review-requested", "assigned"],
                 "id_convention": "github-slug"},
      "slack":  {"enabled": true,  "channels": ["#eng", "#support"],
                 "id_convention": "slack-slug"},
      "email":  {"enabled": false, "id_convention": "email-slug"}
    },
    "id_fallback": "task-slug",
    "default_owner": "Sam",
    "skill_hints": {
      "pr-review": ["code-review", "request-review"],
      "jira":      ["start-ticket"],
      "slack":     ["slack-message"],
      "investigation": ["db-query", "service-cli"]
    }
  }

"skill_hints" maps a task TYPE (or a free-form signal label) to the skill(s) that
help with it. A task can also carry its own skill: the newest event with kind
"skill". /find-work writes that event when a signal label names the work more
specifically than the task type. /start-work and spawn read the event first. With
no skill event, /start-work looks up the task's type here and names the matching
skill in the worker's seed. Configured once at /setup-workspace by scanning the
available skills. Unknown/extra keys are allowed.

"default_owner" is optional. It is the owner that `pwc add-task` gives a new task
when it gets no --owner. `--owner ""` leaves that task unset. Without the key, new
tasks have no owner.

Task ids are meaningful and derived per-source at creation. "id_convention" tells
/find-work how to build a new task's id from a given source:
  - "jira-key"   : use the Jira key itself (e.g. ABC-874).
  - "<p>-slug"   : a prefix plus a slug of the title (e.g. slack-deploy-window).
"id_fallback" is the convention for multi-source or sourceless tasks (default a
plain slug). taskdb.py dedups whatever id is produced; a task that later gains a
Jira key can be `promote`d to it (old id kept as an alias).

Usage:
  sources.py show                 # print the config as JSON (init-empty if absent)
  sources.py set --json -         # replace the whole config from JSON on stdin
  sources.py enabled              # print only the enabled sources (what /find-work scans)
  sources.py skill-hints [--type T]  # the task-type -> skill(s) map (or one type's list)
  sources.py claim [--type T]     # how work is claimed before dispatch, per task type, or {}
  sources.py priority             # the workspace's priority model (P1/P2/P3 rules), or {}
  sources.py routing              # the model/harness routing policy, or {}
  sources.py runhosts             # named remote machines workers can run on, or {}

All output is JSON on stdout; diagnostics on stderr; exit 1 on error.
"""

from __future__ import annotations

import argparse
import json
import sys

from _common import (config_path, emit, fail, multi_workspace_fail,
                     read_json_stdin, workspace_name, workspaces_below)

# Known source kinds and which fields each expects. Validation is advisory — unknown
# keys are allowed (forward-compatible), but a known source missing required fields
# is flagged so /setup-workspace produces something /find-work can actually use.
_KNOWN = {
    "jira": ("project", "jql"),
    "github": ("org",),
    "slack": ("channels",),
    "email": (),
}

_EMPTY = {"sources": {}}


def _load(workspace):
    p = config_path(workspace)
    if not p.exists():
        return dict(_EMPTY)
    try:
        data = json.loads(p.read_text())
    except (ValueError, OSError) as e:
        fail(f"could not read sources config at {p}: {e}")
    if not isinstance(data, dict) or "sources" not in data:
        fail(f"malformed sources config at {p}: expected an object with a 'sources' key")
    return data


def _validate(data) -> list[str]:
    """Return a list of advisory warnings (missing fields on enabled known sources)."""
    warnings = []
    for name, cfg in data.get("sources", {}).items():
        if not isinstance(cfg, dict):
            warnings.append(f"source {name!r} is not an object")
            continue
        if not cfg.get("enabled"):
            continue
        for field in _KNOWN.get(name, ()):
            if not cfg.get(field):
                warnings.append(f"enabled source {name!r} is missing '{field}'")
    return warnings


def cmd_show(args):
    data = _load(args.workspace)
    warnings = _validate(data)
    if warnings:
        for w in warnings:
            print(f"pwc: warning: {w}", file=sys.stderr)
    emit(data)


def cmd_enabled(args):
    """Just the enabled sources — the slice /find-work actually iterates."""
    data = _load(args.workspace)
    enabled = {n: c for n, c in data.get("sources", {}).items()
               if isinstance(c, dict) and c.get("enabled")}
    emit({"sources": enabled})


def skill_hints_for_type(workspace, task_type: str) -> list[str]:
    """Return the configured skill names for one task type.

    Older hand-written configs occasionally used a single string even though the
    documented shape is a list. Preserve that input while keeping callers on a
    consistently list-shaped API.
    """
    hints = (_load(workspace).get("skill_hints", {}) or {}).get(task_type, [])
    if isinstance(hints, str):
        hints = [hints]
    if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
        fail(f"malformed skill_hints entry for task type {task_type!r}: "
             "expected a string or list of strings")
    return [hint.strip().lstrip("/") for hint in hints if hint.strip().lstrip("/")]


def cmd_skill_hints(args):
    """The task-type -> skill(s) map (empty object if none configured).

    /start-work reads this when the task has no `skill` event. If `--type` is
    given, return just that type's hints (a list, possibly empty). With no
    `--type`, return the whole map so /find-work can match a narrower label.
    """
    if args.type:
        emit(skill_hints_for_type(args.workspace, args.type))
    else:
        emit(_load(args.workspace).get("skill_hints", {}) or {})


def cmd_claim(args):
    """The workspace's claim policy per task type (empty object if none configured).

    /pwc-start-work reads this BEFORE a fresh dispatch: it first checks that nobody else
    took the work, then marks it as the user's, then spawns. How work is claimed is
    workspace policy (a Jira assignee, a Slack reaction, a GitHub self-assign), so it
    lives here — NOT hardcoded in the generic skill. Shape:

        "claim": {
          "pr-review": {
            "check": "<free-text prose: how to see that someone else already took it>",
            "steps": ["<free-text prose: one claim action>", "..."]
          }
        }

    A task type with no entry has nothing to claim. The coordinator claims BEFORE the
    spawn even when the type's skill can claim too, because a worker reaches that step
    minutes later and the team's board shows the work as free until then.
    With `--type`, return that type's entry, or {}.
    """
    claim = _load(args.workspace).get("claim", {}) or {}
    if not isinstance(claim, dict):
        fail("malformed claim config: expected an object keyed by task type")
    if args.type:
        entry = claim.get(args.type, {}) or {}
        if not isinstance(entry, dict):
            fail(f"malformed claim entry for task type {args.type!r}: expected an object")
        emit(entry)
    else:
        emit(claim)


def cmd_priority(args):
    """The workspace's priority model (empty object if none configured).

    /pwc-find-work reads this to set `--priority` on queued tasks, and /pwc-pick-work
    and /pwc-show-work read it to rank/label. Priority rules are workspace policy (they
    depend on the workspace's Jira columns, team conventions, single- vs multi-user,
    etc.), so they live here — NOT hardcoded in the generic skills. Shape:

        "priority": {
          "model": "<free-text prose: how P1/P2/P3 are decided here>",
          "tiers": {"1": "...", "2": "...", "3": "..."}   // optional one-line summaries
        }

    Returns {} when unset — the skills then fall back to their built-in generic default
    ("1 = someone's blocked on you, 2 = active work, 3 = solo/research").
    """
    data = _load(args.workspace)
    emit(data.get("priority", {}) or {})


def cmd_routing(args):
    """The workspace's model/harness routing policy (empty object if unset).

    /pwc-find-work reads this when queueing a task to set its `harness` and `model`
    (user-overridable at confirmation); /pwc-start-work dispatches with whatever the
    task carries. Routing is workspace policy — which models/subscriptions are
    available and what kind of work each is trusted with — so it lives here, NOT
    hardcoded in the skills. Shape:

        "routing": {
          "default": {"harness": "claude", "model": null},   // null model = harness default
          "rules": [                                          // first match wins
            {"match": {"type": "slack"}, "harness": "claude", "model": "haiku",
             "why": "quick replies don't need a big model"}
          ],
          "notes": "<free-text guidance for judgment calls the rules don't cover>"
        }

    The rules are guidance the coordinator applies with judgment (like the priority
    model), not a mechanical matcher. Returns {} when unset — the skills then default
    everything to the claude harness with its default model.
    """
    data = _load(args.workspace)
    emit(data.get("routing", {}) or {})


def cmd_runhosts(args):
    """Named remote machines workers can run on (empty object if unset).

    A task with `runhost` set is dispatched over SSH into a tmux session on that
    machine (so it survives this laptop sleeping); NULL runhost = this machine.
    /pwc-start-work resolves the task's runhost here to get the SSH target and the
    remote workspace root (for mapping the task's workdir to a remote cwd). Shape:

        "runhosts": {
          "buildbox": {
            "ssh": "buildbox",                    // ssh target (~/.ssh/config alias)
            "workspace_root": "/Users/me/work/acme", // remote equivalent of this workspace
            "pre": "…",                                // optional: how to bring the host up
            "notes": "what this host is good for / can't reach"
          }
        }

    Returns {} when unset — every worker then runs locally.
    """
    data = _load(args.workspace)
    emit(data.get("runhosts", {}) or {})


def cmd_set(args):
    """Replace the whole config from a JSON body on stdin (--json -)."""
    if args.json != "-":
        fail("set: only --json - (read from stdin) is supported")
    data = read_json_stdin()
    if not isinstance(data, dict) or "sources" not in data:
        fail("set: stdin must be a JSON object with a 'sources' key")
    p = config_path(args.workspace)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n")
    warnings = _validate(data)
    for w in warnings:
        print(f"pwc: warning: {w}", file=sys.stderr)
    emit({"written": str(p), "sources": list(data["sources"].keys())})


# Every sources subcommand READS the config except `set`, which rewrites it. Reads
# fan out across the workspaces below a parent directory; a write must pin to one.
_WRITE_OPS = frozenset({"set"})


def _capture(func, args, root):
    """Run a sources read op against `root` and parse its JSON, or None if it failed.

    Mirrors taskdb.py's `_capture`: the cmd_* handlers all `emit()` to stdout, so we
    redirect stdout, run the handler with `--workspace root`, and parse what it wrote.
    One bad workspace must not kill the sweep.
    """
    import contextlib
    import copy
    import io

    sub = copy.copy(args)
    sub.workspace = str(root)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            func(sub)
    except SystemExit:
        return None
    except Exception:  # noqa: BLE001 — one bad workspace must not kill the sweep
        return None
    text = buf.getvalue().strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _multi_workspace(args, roots) -> bool:
    """Handle a sources op invoked from a PARENT of several workspaces. True if handled.

    Sources config is per-workspace, so a read from the coordination vantage point
    (~/work, holding acme/ and side-projects/) fans out and returns a dict keyed by
    workspace name — each value is that workspace's normal payload. /find-work iterates
    the keys, scanning each workspace's own sources and queueing into that same board.

    A write (`set`) belongs to exactly ONE workspace's config, so it never fans out:
    from a parent we refuse and demand --workspace, matching taskdb's write-pins rule.
    """
    if args.cmd in _WRITE_OPS:
        multi_workspace_fail(roots, f"sources {args.cmd}")
        return True
    per_workspace = {}
    for root in roots:
        out = _capture(args.func, args, root)
        if out is not None:
            per_workspace[workspace_name(root)] = out
    emit({"workspaces": per_workspace})
    return True


def main(argv=None):
    p = argparse.ArgumentParser(prog="sources.py", description=__doc__)
    p.add_argument("--workspace", help="workspace root (default: discover from cwd)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show").set_defaults(func=cmd_show)
    sub.add_parser("enabled").set_defaults(func=cmd_enabled)
    s = sub.add_parser("set")
    s.add_argument("--json", metavar="-", required=True)
    s.set_defaults(func=cmd_set)
    s = sub.add_parser("skill-hints")
    s.add_argument("--type", help="return only this task type's hints (a list)")
    s.set_defaults(func=cmd_skill_hints)
    s = sub.add_parser("claim")
    s.add_argument("--type", help="return only this task type's claim entry (an object)")
    s.set_defaults(func=cmd_claim)
    sub.add_parser("priority").set_defaults(func=cmd_priority)
    sub.add_parser("routing").set_defaults(func=cmd_routing)
    sub.add_parser("runhosts").set_defaults(func=cmd_runhosts)
    args = p.parse_args(argv)

    # Standing in a PARENT of several workspaces (~/work), with no --workspace? Discovery
    # walking UP finds nothing there — but it's the coordination vantage point. Fan reads
    # out (keyed by workspace) and pin writes down, exactly as taskdb.py does.
    if not args.workspace:
        roots = workspaces_below()
        if roots:
            _multi_workspace(args, roots)
            return

    try:
        args.func(args)
    except Exception as e:  # noqa: BLE001
        fail(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
