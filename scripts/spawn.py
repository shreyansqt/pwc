#!/usr/bin/env python3
"""Spawn a PWC worker in a new iTerm2 tab, in the task's harness.

Builds the harness's launch invocation (default `claude`: fresh `--session-id
<uuid>` + seed prompt, or `--resume <uuid>`) and runs it in a new tab of the
workspace's iTerm2 tab group, titled after the task. The group is named after
the workspace directory; when it does not exist yet, the tab opens in the
current window and becomes the group's first member. Each worker gets its own
full-width tab (Cmd-1/2/... to switch); the coordinator's tab is untouched.
The new tab opens **in the background**. `select=False` asks iTerm2 not to
focus it; builds that ignore that field still switch focus, so we remember the
active tab beforehand and re-activate it immediately after. Brief flicker; user
stays where they were. Prints session id, mode, and placement as JSON. It does not record
the worker session — the dispatch skill calls `pwc set-session` for that — but
explicit routing and skill-hint overrides append audit events to the task timeline.

Harnesses (`--harness`, default claude):
  claude    — fully supported: pre-allocated session id (identity, liveness via
              pgrep, resume via --resume), seed as positional prompt.
  opencode  — session-tracked too (verified 2026-07-10 on v1.17.18): a fresh spawn
              PRE-CREATES the session via a transient `opencode serve` +
              POST /session (the id is known before the worker exists), then
              launches `opencode --session <ses_id>` — the id is in the process
              argv, so pgrep liveness works, and resume is the same `--session`
              attach. Seed is TYPED into its TUI by spawn() — `--prompt` does NOT
              work interactively (verified 2026-07-13: leaves the composer empty
              and the worker idle at $0.00). Model via --model. Note: on a fresh spawn the
              session id is MINTED HERE (opencode ids aren't chooseable), so the
              caller must record the RETURNED session_id, not one it generated.
  codex     — session-tracked too: a fresh spawn PRE-CREATES and PRIMES the
              session via `codex app-server` JSON-RPC (`thread/start` mints the
              uuid, then one minimal `turn/start` makes it resumable), then
              launches `codex resume <uuid> '<seed>'` — resume
              accepts a positional prompt and -m/--model, and the uuid in argv
              gives pgrep liveness. The positional prompt auto-submits (verified
              2026-08-31 on v0.151.0).               PWC workers also pass
              `-c sandbox_workspace_write.network_access=true` (supported by
              codex-cli 0.145.0) so hub-backed workspace calls can reach their
              task store without changing the user's global Codex sandbox policy.
              When the model row carries an effort, the same launch passes
              `-c model_reasoning_effort="<level>"` (codex-cli 0.167.0; the level
              is a config override and must precede the `resume` subcommand).
              Resume uses that flag too. Other harnesses can read the same
              field later; Codex and the T3 launcher apply it today. The T3
              launcher passes it as `t3 thread start --option <id>=<level>`
              when that t3 build has the flag (see T3_EFFORT_OPTION).
              Like opencode, the id is MINTED HERE on a fresh spawn — record the
              RETURNED session_id.
Verify a new harness's flags on first real use and update its builder here.

Requires iTerm2 running with the Python API enabled
(Preferences -> General -> Magic -> Enable Python API) and
`pip install 'iterm2>=2.24'`. Tab groups need iTerm2 3.7.4 or newer; an older
build still opens the tab, ungrouped. Fails with a clear message (never hangs)
if it can't connect.

Remote workers (`--ssh <target>`, claude harness only for now): the worker runs on
a named machine inside a REMOTE TMUX SESSION, so it survives this laptop sleeping
or the tab closing — the iTerm tab is just a viewport (`ssh -t <target> tmux
new-session -A -s pwc-<task> …`; reattach anytime with the same command). The seed
is STAGED to a file on the remote host first (`~/.pwc/seeds/<uuid>.txt` via ssh
stdin) and the launch reads it with `$(cat …)` — long multiline seeds never pass
through nested shell quoting. `--cwd` must be the REMOTE path (the dispatch skill
maps the task's workdir through the runhost's `workspace_root`). Because that path
is remote, it CANNOT locate the local task store: the workspace is resolved from
`--local-root` (default: the invocation directory) instead. Liveness still works:
the pre-allocated uuid is in the remote claude's argv, and worker_status.py greps
it over ssh.

`--resume` is STRICT: if the named session's transcript can't be found (locally,
or over ssh for a remote worker) the spawn FAILS rather than silently starting a
fresh session. Resuming is asked for exactly when the prior context matters, and
a silent downgrade is indistinguishable from success until the worker turns out
to have forgotten everything.

Usage:
  spawn.py --task <id> --cwd <dir>
           [--ssh <target>] [--runhost <name>] [--local-root <dir>]
           [--session-id <uuid>] [--resume]
           [--prompt-file <path> | --prompt -] [--name <display-name>]
           [--notify]   (t3 launcher: register the thread with t3-notify)

  spawn.py --task <id> --cwd <dir>
           --force-model --force-reason "<why>" --harness <h> --model <m>
           [--session-id <uuid>] [--resume] ...

  spawn.py --task <id> --cwd <dir>
           --skip-skill-hint --skip-skill-reason "<why>" ...

Harness/model are read from the task record (set by `pwc route`). The
--harness/--model flags require --force-model + --force-reason and log an
audit event — they are the locked-down override, not everyday flags.
On a fresh spawn, the seed must name the skill that owns the task. A `skill`
event on the task wins: find-work writes it when the task type is too broad to
decide the skill. With no skill event, every skill configured for the task type
must be named. Omitting one requires --skip-skill-hint + --skip-skill-reason and
records the deviation on the task timeline. Resumes are exempt because the worker
already has its process context.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from _common import emit, fail, find_workspace_root, now_iso


def session_slug(cwd: str) -> str:
    """Claude Code's transcript dir name for a cwd.

    Claude Code replaces every character that is not a letter or a digit with
    "-", not only "/". So `_playground` becomes `-playground` (seen 11.11.2026).
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(cwd).resolve()))


def transcript_path(cwd: str, session_id: str) -> Path:
    return (Path.home() / ".claude" / "projects"
            / session_slug(cwd) / f"{session_id}.jsonl")


def machine_label() -> str:
    """Short name of THIS machine, shown in Claude session and tab names so that
    sessions from several machines can be told apart in the Claude app.

    Order: env PWC_MACHINE_NAME, then the first line of ~/.config/pwc/machine-name
    (for example "🖥️ mini"), then the short hostname."""
    env = os.environ.get("PWC_MACHINE_NAME", "").strip()
    if env:
        return env
    try:
        line = (Path.home() / ".config" / "pwc" / "machine-name").read_text(encoding="utf-8").splitlines()[0].strip()
        if line:
            return line
    except (OSError, IndexError):
        pass
    import socket
    return socket.gethostname().split(".")[0]


def session_name(title: str | None) -> str | None:
    """The Claude session name for a worker."""
    return title or None


def _build_claude(*, session_id, resume, cwd, seed_prompt, model, title=None):
    """The fully-supported harness. On a FRESH spawn the seed is passed as
    `claude`'s positional prompt argument, so claude ingests it as the first user
    message and starts working immediately — reliably, with no TUI timing race.

    This replaces the old approach of launching claude bare and then typing the
    seed into its input box once the TUI drew. That screen-scrape-then-type path
    was fragile: it polled the rendered screen for claude's footer markers within a
    timeout, and on a slow (cold) start the timeout fired and the seed was simply
    NOT typed (`seed: "not-typed"`), forcing the user to copy-paste it by hand. A
    positional prompt has none of that — claude's own startup consumes it, so there
    is nothing to time. (Interactive `claude [prompt]` stays interactive; only
    `-p/--print` makes it one-shot, which we never pass.) The long multiline seed
    is shell-quoted via `shlex.quote`, so quoting is not a concern.

    Trade-off: a positional prompt AUTO-SUBMITS — the worker starts on the seed
    rather than letting the user review it un-submitted first. That's the chosen
    behavior (the seed is the same load-context-then-start-ticket boilerplate every
    time, and reliable delivery matters more than the review gate).

    On RESUME the resumed session already carries its full prior context, so a seed
    is optional — but when one IS given it is a *follow-up* (a new ask for the
    resumed worker, e.g. "answer this teammate's question"), and it is appended as
    the positional prompt just like a fresh spawn. `claude --resume <id> '<prompt>'`
    resumes with history intact AND auto-submits the prompt (verified 2026-07-07),
    so a resume-with-follow-up needs no hand-paste. Resume with no seed stays bare.
    """
    args = ["claude"]
    if model:
        args += ["--model", model]
    name = session_name(title)
    if name:
        args += ["--name", name]
    mode = "fresh"
    if resume:
        # An explicit --resume that cannot find its transcript must FAIL, not
        # quietly become a fresh session. Resuming is asked for precisely when
        # the prior context is the point; silently discarding it looks identical
        # to success at the call site and only shows up later as a worker that
        # has forgotten everything. The usual cause is a cwd/slug mismatch —
        # transcripts are keyed by the cwd they ran in, so a moved workspace (or
        # a task whose board and transcript disagree) sends the lookup to a slug
        # that was never written.
        tp = transcript_path(cwd, session_id)
        if not tp.exists():
            fail(f"--resume: no transcript for session {session_id} at {tp}\n"
                 f"\n"
                 f"claude keys transcripts by the cwd they ran in, so this "
                 f"usually means the session ran somewhere else — check "
                 f"{Path.home() / '.claude' / 'projects'} for the slug that "
                 f"actually holds {session_id}.jsonl, and spawn with a --cwd "
                 f"that matches it (or move the transcript to this cwd's slug).\n"
                 f"\n"
                 f"to start a NEW session instead, drop --resume.")
        args += ["--resume", session_id]
        mode = "resume"
        if seed_prompt:
            args.append(seed_prompt)  # follow-up on resume -> claude auto-submits it
    else:
        args += ["--session-id", session_id]
        if seed_prompt:
            args.append(seed_prompt)  # positional prompt -> claude auto-submits it
    return mode, args, session_id


_OPENCODE_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"


def _opencode_session_exists(session_id: str) -> bool:
    """Read-only peek into opencode's session store. On ANY doubt (schema moved,
    db missing/locked) say True — attaching to a missing session fails visibly in
    the worker tab, which beats silently minting a fresh session on a resume."""
    try:
        import sqlite3
        conn = sqlite3.connect(f"file:{_OPENCODE_DB}?mode=ro", uri=True, timeout=2)
        try:
            return conn.execute(
                "SELECT 1 FROM session WHERE id = ?", (session_id,)
            ).fetchone() is not None
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return True


def _preallocate_opencode_session(cwd: str, title: str) -> str:
    """Create an opencode session BEFORE the worker exists and return its id.

    opencode has no `session create` CLI and its ids aren't chooseable, but its
    server API mints one: start a transient `opencode serve` in the worker's cwd
    (sessions are directory-bound), POST /session, shut the server down. The
    session persists in opencode's store (verified 2026-07-10), so the later
    `opencode --session <id>` launch attaches to it.
    """
    import json as _json
    import socket
    import subprocess
    import time
    import urllib.request

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        ["opencode", "serve", "--port", str(port)],
        cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 20
        while True:
            if proc.poll() is not None:
                fail("opencode serve exited before becoming ready")
            try:
                urllib.request.urlopen(f"{base}/session", timeout=1)
                break
            except OSError:
                if time.time() > deadline:
                    fail("opencode serve did not become ready within 20s")
                time.sleep(0.3)
        req = urllib.request.Request(
            f"{base}/session",
            data=_json.dumps({"title": title}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            session = _json.loads(resp.read())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    sid = session.get("id")
    if not sid:
        fail(f"opencode POST /session returned no id: {session}")
    return sid


def _build_opencode(*, session_id, resume, cwd, seed_prompt, model,
                    title=None, dry_run=False):
    """Session-tracked like claude, with inverted id flow: claude accepts a
    caller-chosen uuid, opencode mints its own — pre-created here on a fresh
    spawn so it's still known before the worker process exists. Both fresh and
    resume launch `opencode --session <id>`, so the id sits in the process argv
    (pgrep liveness) either way.

    SEED DELIVERY DIFFERS FROM CLAUDE, and the difference is not cosmetic.
    `claude '<prompt>'` AUTO-SUBMITS its positional prompt; interactive
    `opencode --prompt '<text>'` only PRE-FILLS the input box and waits for the
    user to hit enter. Verified live 2026-07-13 on v1.17.18: a worker spawned with
    --prompt sat idle with 0 messages and $0.00 cost — the seed was on screen but
    never sent. (spawn.py's own docstring had flagged this as "verify on first
    interactive use"; this was that use, and the assumption was false.)

    So the caller must SUBMIT it. `needs_submit` in the build result tells spawn()
    to send a bare newline into the tab once the TUI has drawn. We do NOT use
    `opencode run` (which does auto-submit) because that is the non-interactive
    one-shot mode — it prints and exits, leaving no live session for the user to
    take over, which is the entire point of a worker tab.
    """
    if resume and session_id and _opencode_session_exists(session_id):
        mode = "resume"
    else:
        mode = "fresh"
        session_id = ("ses_DRYRUN-not-created" if dry_run
                      else _preallocate_opencode_session(cwd, title or "PWC worker"))
    args = ["opencode", "--session", session_id]
    if model:
        args += ["--model", model]
    # NOTE: the seed is deliberately NOT passed as `--prompt`. Verified live
    # 2026-07-13 (v1.17.18): interactive `opencode --prompt '<text>'` does not put
    # the text into the TUI's input box at all — the worker comes up with an EMPTY
    # composer and sits idle (0 messages, $0.00), while the seed text is left behind
    # in the shell. Pressing enter afterwards submits nothing. So spawn() TYPES the
    # seed into the session after the TUI has drawn (see _type_seed) — the same
    # send-text-to-the-session mechanism the claude path already relies on, and the
    # only one observed to actually deliver a seed to opencode.
    return mode, args, session_id


_CODEX_HOME = Path(
    os.environ.get("CODEX_HOME", Path.home() / ".codex")
).expanduser()
_CODEX_SESSIONS = _CODEX_HOME / "sessions"
_CODEX_STATE_DB = _CODEX_HOME / "state_5.sqlite"
_CODEX_PRIME_PROMPT = (
    "You are being set up as a PWC worker session. "
    "Reply with exactly: ready. Do nothing else."
)


def _codex_session_exists(session_id: str) -> bool:
    """Return whether Codex knows a resumable thread with this id.

    Codex 0.151.0 moved thread discovery to ``state_5.sqlite``. A row from an
    empty ``thread/start`` is not enough: Codex rejects it with "no rollout
    found". A first message, preview, or token count shows that at least one real
    turn reached persistent storage. Keep the rollout lookup for older Codex
    versions and sessions that have not migrated.

    On a database error, attach when no legacy file is visible. Codex will then
    report the authoritative error in the worker tab. This preserves the old
    fail-visible behavior for an unknown future schema.
    """
    db_checked = False
    try:
        import sqlite3
        conn = sqlite3.connect(
            f"file:{_CODEX_STATE_DB}?mode=ro", uri=True, timeout=2,
        )
        try:
            row = conn.execute(
                "SELECT first_user_message, preview, tokens_used "
                "FROM threads WHERE id = ?", (session_id,),
            ).fetchone()
            db_checked = True
            if row is not None and (row[0] or row[1] or row[2] > 0):
                return True
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - fall back to legacy storage
        pass

    try:
        if next(_CODEX_SESSIONS.glob(
                f"*/*/*/rollout-*-{session_id}.jsonl"), None) is not None:
            return True
    except OSError:
        return True
    return not db_checked


def _preallocate_codex_session(cwd: str, title: str, model: str | None) -> str:
    """Mint and prime a Codex session before the worker exists.

    Codex 0.151.0 records an empty ``thread/start`` row in SQLite, but refuses to
    resume it. Complete one harmless setup turn first. The real task seed remains
    a follow-up supplied to the interactive worker, so task work never runs in
    this transient app-server process.
    """
    import json as _json
    import subprocess
    import time

    proc = subprocess.Popen(
        ["codex", "app-server"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, cwd=cwd,
    )

    def send(obj):
        proc.stdin.write(_json.dumps(obj) + "\n")
        proc.stdin.flush()

    sid = None
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"clientInfo": {"name": "pwc", "title": "PWC",
                                        "version": "1.0"}}})
        send({"jsonrpc": "2.0", "id": 2, "method": "thread/start",
              "params": {"cwd": cwd}})

        def read_reply(rpc_id, what):
            deadline = time.time() + 20
            while time.time() < deadline:
                line = proc.stdout.readline()
                if not line:
                    fail(f"codex app-server exited before answering {what}")
                try:
                    msg = _json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") == rpc_id:
                    if "error" in msg:
                        fail(f"codex {what} failed: {msg['error'].get('message')}")
                    return msg["result"]
            fail(f"codex app-server did not answer {what} within 20s")

        thread = read_reply(2, "thread/start")["thread"]
        sid = thread.get("id") or thread.get("sessionId")
        if not sid:
            fail(f"codex thread/start returned no thread id: {thread}")

        turn_params = {
            "threadId": sid,
            "input": [{"type": "text", "text": _CODEX_PRIME_PROMPT}],
        }
        if model:
            turn_params["model"] = model
        send({"jsonrpc": "2.0", "id": 3, "method": "turn/start",
              "params": turn_params})

        turn_accepted = False
        turn_completed = None
        deadline = time.time() + 60
        while time.time() < deadline and not (turn_accepted and turn_completed):
            line = proc.stdout.readline()
            if not line:
                fail("codex app-server exited while priming the session")
            try:
                msg = _json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == 3:
                if "error" in msg:
                    fail("codex turn/start failed: "
                         f"{msg['error'].get('message')}")
                turn_accepted = True
            if (msg.get("method") == "turn/completed"
                    and msg.get("params", {}).get("threadId") == sid):
                turn_completed = msg["params"]["turn"]
        if not turn_accepted or turn_completed is None:
            fail("codex app-server did not complete the setup turn within 60s")
        if turn_completed.get("status") != "completed":
            fail("codex setup turn ended with status "
                 f"{turn_completed.get('status', 'unknown')}")

        send({"jsonrpc": "2.0", "id": 4, "method": "thread/name/set",
              "params": {"threadId": sid, "name": title}})
        read_reply(4, "thread/name/set")
    finally:
        # Let app-server flush its SQLite state before the interactive resume.
        try:
            proc.stdin.close()
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.terminate()
    return sid


# `codex debug models` on codex-cli 0.167.0 (2026-11-10). gpt-6.1-sol and
# gpt-6.1-terra both list every one of these. Some older slugs omit `ultra`.
# Codex's own default for those two models is `low`, so a missing flag is not
# "whatever the table says".
CODEX_REASONING_EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra")


def _codex_effort_args(effort: str | None) -> list[str]:
    """`-c model_reasoning_effort=...` or nothing. The value is a TOML string,
    same shape as the CLI's own `-c model="o3"` example. Global `-c` flags have
    to precede the `resume` subcommand."""
    if not effort:
        return []
    if effort not in CODEX_REASONING_EFFORTS:
        fail(f"codex effort {effort!r} is not one of "
             f"{', '.join(CODEX_REASONING_EFFORTS)} "
             f"(codex-cli 0.167.0, `codex debug models`)")
    return ["-c", f'model_reasoning_effort="{effort}"']


def _build_codex(*, session_id, resume, cwd, seed_prompt, model,
                 title=None, dry_run=False, effort=None):
    """Session-tracked like claude/opencode, same inverted id flow as opencode.

    Codex mints the uuid and PWC primes it before a fresh spawn. Both fresh and
    resume launch ``codex resume <uuid>``. The uuid stays in the process argv for
    liveness checks. ``codex resume`` accepts a model and positional prompt.
    """
    if resume:
        if not session_id:
            fail("--resume requires --session-id for the codex harness")
        if not dry_run and not _codex_session_exists(session_id):
            fail(f"--resume: no resumable codex thread {session_id}\n"
                 "\n"
                 "to start a NEW session instead, drop --resume.")
        mode = "resume"
    else:
        mode = "fresh"
        session_id = ("00000000-DRYRUN-not-created" if dry_run
                      else _preallocate_codex_session(
                          cwd, title or "PWC worker", model))
    # Absolute path: `codex` is an npm global under one mise node version, so in
    # a repo whose .nvmrc pins a different node it vanishes from the worker
    # shell's PATH ("command not found", kontax-backend/smarta-systems
    # 2026-07-13). Resolve it on the coordinator's PATH at build time instead.
    codex_bin = shutil.which("codex") or "codex"
    # PWC workers in hub-backed workspaces need to reach the hub. Scope this to
    # spawned workers rather than requiring users to loosen ~/.codex/config.toml.
    # codex-cli 0.145.0 supports config overrides via -c.
    args = [codex_bin, "-c", "sandbox_workspace_write.network_access=true",
            *_codex_effort_args(effort),
            "resume", session_id]
    if model:
        args += ["--model", model]
    if seed_prompt:
        args.append(seed_prompt)
    return mode, args, session_id


_GROK_SESSIONS = Path.home() / ".grok" / "sessions"


def _grok_session_exists(session_id: str) -> bool:
    """Grok keeps each session in ~/.grok/sessions/<url-encoded cwd>/<uuid>/."""
    try:
        return next(_GROK_SESSIONS.glob(f"*/{session_id}"), None) is not None
    except OSError:
        return True  # unreadable store: attach and let grok report the error


def _build_grok(*, session_id, resume, cwd, seed_prompt, model):
    """Grok Build — the same shape as claude (verified 2026-10-13 on grok 1.0.52).

    `-s <uuid>` names a NEW session, so the id is chosen here and sits in argv for
    pgrep liveness; `-r <uuid>` resumes it. The positional prompt is the first user
    message. `--permission-mode auto` matches how claude workers run.
    """
    grok_bin = shutil.which("grok") or str(Path.home() / ".grok" / "bin" / "grok")
    args = [grok_bin, "--permission-mode", "auto"]
    if model:
        args += ["-m", model]
    if resume:
        if not _grok_session_exists(session_id):
            fail(f"--resume: no grok session {session_id} under {_GROK_SESSIONS}\n"
                 "\n"
                 "to start a NEW session instead, drop --resume.")
        args += ["-r", session_id]
        mode = "resume"
    else:
        args += ["-s", session_id]
        mode = "fresh"
    if seed_prompt:
        args.append(seed_prompt)
    return mode, args, session_id


def grok_trusts(cwd: str) -> bool:
    """Does Grok trust `cwd` (or a parent)? Grok loads AGENTS.md, project
    instructions and skills ONLY in a trusted folder (PWC coordinator finding,
    2026-10-13). Grok asks in its TUI; PWC never grants trust on the user's behalf,
    it only warns."""
    import tomllib
    try:
        data = tomllib.loads((Path.home() / ".grok" / "trusted_folders.toml")
                             .read_text())
    except (OSError, ValueError):
        return False
    target = Path(cwd).resolve()
    for folder, entry in (data.get("folders") or {}).items():
        if isinstance(entry, dict) and entry.get("trusted"):
            root = Path(folder).resolve()
            if target == root or root in target.parents:
                return True
    return False


_CURSOR_HOME = Path.home() / ".cursor"


def _cursor_bin() -> str:
    return shutil.which("cursor-agent") or str(Path.home() / ".local" / "bin"
                                               / "cursor-agent")


def _cursor_session_exists(session_id: str) -> bool:
    """Cursor keeps each chat in ~/.cursor/chats/<md5 of cwd>/<chat id>/. The folder
    appears with the chat's FIRST turn, not at `create-chat`."""
    try:
        return next((_CURSOR_HOME / "chats").glob(f"*/{session_id}"), None) is not None
    except OSError:
        return True  # unreadable store: attach and let cursor-agent report the error


def _preallocate_cursor_chat(cwd: str) -> str:
    """`cursor-agent create-chat` mints an empty chat and prints its id. It runs no
    model turn, so it costs no quota (verified 2026-10-21 on 2026.10.01)."""
    import subprocess
    try:
        out = subprocess.run([_cursor_bin(), "create-chat"], cwd=cwd,
                             capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        fail(f"cursor-agent create-chat failed: {type(e).__name__}: {e}")
    chat_id = out.stdout.strip().splitlines()[-1:] or [""]
    if out.returncode != 0 or not chat_id[0]:
        fail(f"cursor-agent create-chat returned no chat id (exit {out.returncode}): "
             f"{(out.stdout + out.stderr).strip()[:300]}")
    return chat_id[0]


def _build_cursor(*, session_id, resume, cwd, seed_prompt, model, dry_run=False):
    """Cursor CLI. Session-tracked with the codex-style inverted id flow: a fresh
    spawn mints the chat with `create-chat`, and the caller records the RETURNED id.
    Fresh and resume both launch `--resume <id>`, so the id is in argv for pgrep
    liveness. The positional prompt auto-submits, on a fresh chat and on a resume
    (verified live 2026-10-21 on 2026.10.01). `--auto-review` lets a classifier run
    safe tool calls and ask for the rest, the nearest match to claude's auto mode.
    """
    if resume:
        if not session_id:
            fail("--resume requires --session-id for the cursor-agent harness")
        if not dry_run and not _cursor_session_exists(session_id):
            fail(f"--resume: no cursor chat {session_id} under "
                 f"{_CURSOR_HOME / 'chats'}\n"
                 "\n"
                 "to start a NEW session instead, drop --resume.")
        mode = "resume"
    else:
        mode = "fresh"
        session_id = ("00000000-DRYRUN-not-created" if dry_run
                      else _preallocate_cursor_chat(cwd))
    args = [_cursor_bin(), "--resume", session_id, "--auto-review"]
    if model:
        args += ["--model", model]
    if seed_prompt:
        args.append(seed_prompt)
    return mode, args, session_id


def cursor_trusts(cwd: str) -> bool:
    """Does Cursor trust `cwd` (or a parent)? Without trust, cursor-agent stops at a
    "Workspace Trust Required" question and sends the seed only after the answer.
    Cursor writes one ~/.cursor/projects/<slug>/.workspace-trusted file per trusted
    folder, and a trusted parent covers its subfolders (both verified 2026-10-21).
    Like grok, PWC never grants trust on the user's behalf; it only warns."""
    import json as _json
    target = Path(cwd).resolve()
    for marker in (_CURSOR_HOME / "projects").glob("*/.workspace-trusted"):
        try:
            folder = _json.loads(marker.read_text()).get("workspacePath")
        except (OSError, ValueError, AttributeError):
            continue
        if folder:
            root = Path(folder).resolve()
            if target == root or root in target.parents:
                return True
    return False


_AGY_PRIME_PROMPT = _CODEX_PRIME_PROMPT


def _preallocate_agy_conversation(cwd: str, model: str | None) -> str:
    """Mint an Antigravity conversation before the worker exists.

    agy has no flag to choose a conversation id. One tiny headless turn creates the
    conversation and prints its id (verified 2026-10-13 on agy 1.3.4); the worker
    then attaches with `--conversation <id>`. The turn costs one small request of the
    Google AI quota.
    """
    import json as _json
    import subprocess
    cmd = ["agy", "-p", _AGY_PRIME_PROMPT, "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                             timeout=120)
        data = _json.loads(out.stdout or "null")
    except subprocess.TimeoutExpired:
        fail("agy did not finish the setup turn within 120s")
    except (OSError, ValueError) as e:
        fail(f"agy setup turn failed: {type(e).__name__}: {e}")
    if not isinstance(data, dict) or data.get("status") != "SUCCESS" \
            or not data.get("conversation_id"):
        fail(f"agy setup turn returned no conversation id: {str(data)[:300]}")
    return data["conversation_id"]


def _build_agy(*, session_id, resume, cwd, seed_prompt, model, dry_run=False):
    """Antigravity CLI. Session-tracked with the codex-style inverted id flow: agy
    mints the conversation id, so a fresh spawn pre-creates it and the caller must
    record the RETURNED id. `-i <prompt>` starts the TUI with the seed submitted.
    `--mode accept-edits` lets it edit files and still ask before shell commands.
    """
    if resume:
        if not session_id:
            fail("--resume requires --session-id for the agy harness")
        mode = "resume"
    else:
        mode = "fresh"
        session_id = ("00000000-DRYRUN-not-created" if dry_run
                      else _preallocate_agy_conversation(cwd, model))
    args = [shutil.which("agy") or "agy", "--conversation", session_id,
            "--mode", "accept-edits"]
    if model:
        args += ["--model", model]
    if seed_prompt:
        args += ["-i", seed_prompt]
    return mode, args, session_id


# session_tracked = the harness's session id is known at spawn time and appears in
# the worker's argv, so identity (`pwc set-session`), pgrep liveness, and resume
# all work. claude/grok: caller-chosen uuid. opencode/codex: pre-created via their
# server APIs; agy/cursor-agent: pre-created by a CLI call (they mint the id —
# callers record the returned one).
#
# needs_submit = the harness PRE-FILLS its seed into the input box but does not send
# it, so spawn() must type a newline once the TUI has drawn. claude auto-submits a
# positional prompt; opencode --prompt does NOT (verified live 2026-07-13: a worker
# spawned without this sat idle at 0 messages / $0.00 — the seed was visible on
# screen and never sent). codex's `resume <id> '<prompt>'` is the same shape as
# claude's and auto-submits (verified live 2026-08-31 on codex-cli 0.151.0).
_BUILDERS = {
    "claude": (_build_claude, True, False),   # (builder, session_tracked, needs_submit)
    "opencode": (_build_opencode, True, True),
    "codex": (_build_codex, True, False),
    "grok": (_build_grok, True, False),
    "cursor-agent": (_build_cursor, True, False),
    "agy": (_build_agy, True, False),
}


_SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]


def _tmux_name(task: str) -> str:
    """tmux session names reject '.' and ':'; keep it simple and predictable."""
    import re
    return "pwc-" + re.sub(r"[^A-Za-z0-9_-]", "-", task)


def tab_title(*, name, task, harness, model):
    """The iTerm2 tab title: what the task is, AND what is running it.

    With routing in play, different workers now run on different harnesses and
    models — and the tab bar is the only place you see them side by side. A title
    that says only the task leaves you unable to tell the DeepSeek worker from the
    Opus one, which is exactly the thing you're now making cost/quality tradeoffs
    about. So the runner is part of the title, not just the JSON result.

        SMT-921 · fix login retry [claude/opus]
        pwc-routing · deepseek-v4-pro [opencode]

    The model is shown bare (its dispatch id's last segment — the provider prefix is
    noise in a tab bar); the harness qualifies it. A model-less worker (harness
    default) shows just the harness.
    """
    base = name or task
    short_model = (model or "").split("/")[-1]
    runner = f"{harness}/{short_model}" if short_model else (harness or "")
    return f"{base} [{runner}]" if runner else base


def _ssh_run(target, command, *, input_text=None, what=""):
    """Run a non-interactive command on the remote host; fail loudly."""
    import subprocess
    result = subprocess.run(
        ["ssh", *_SSH_OPTS, target, command],
        input=input_text, capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        fail(f"ssh {target} failed ({what or command}): "
             f"{(result.stderr or result.stdout).strip()[:200]}")
    return result.stdout


def build_remote_claude_command(*, ssh_target, session_id, resume, cwd,
                                seed_prompt, model, task, dry_run):
    """Build the ssh+tmux launch for a REMOTE claude worker.

    Fresh AND resume run inside `tmux new-session -A -s pwc-<task>` on the remote
    host — `-A` attaches if the session already exists, so the same command is
    also how the user reopens a live worker's viewport. The seed is staged to
    `~/.pwc/seeds/<uuid>.txt` on the remote host (via ssh stdin, never nested
    quoting) and consumed with `$(cat …)` as claude's positional prompt.
    `~/.local/bin` is prepended to PATH inside the session because claude's
    native install lives there and non-login shells don't have it.
    """
    remote_transcript = (f"$HOME/.claude/projects/"
                         f"{cwd.replace('/', '-')}/{session_id}.jsonl")
    mode = "fresh"
    if resume:
        # Same rule as the local builder: an explicit --resume that can't find
        # its transcript FAILS rather than silently starting a fresh session.
        # A dry run can't ssh out to check, so it takes --resume at its word and
        # reports mode=resume — the real spawn is what verifies.
        if dry_run:
            mode = "resume"
        else:
            exists = _ssh_run(
                ssh_target, f'test -f "{remote_transcript}" && echo yes || echo no',
                what="remote transcript check").strip() == "yes"
            if not exists:
                fail(f"--resume: no transcript for session {session_id} on "
                     f"{ssh_target} at {remote_transcript}\n"
                     f"\n"
                     f"claude keys transcripts by the cwd they ran in, so this "
                     f"usually means the session ran under a different --cwd on "
                     f"that host.\n"
                     f"\n"
                     f"to start a NEW session instead, drop --resume.")
            mode = "resume"

    inner_parts = ['export PATH="$HOME/.local/bin:$PATH"',
                   f"cd {shlex.quote(cwd)}"]
    claude_cmd = "claude"
    if model:
        claude_cmd += f" --model {shlex.quote(model)}"
    if mode == "resume":
        claude_cmd += f" --resume {session_id}"
    else:
        claude_cmd += f" --session-id {session_id}"
    if seed_prompt:
        seed_path = f"$HOME/.pwc/seeds/{session_id}.txt"
        if not dry_run:
            _ssh_run(ssh_target, 'mkdir -p "$HOME/.pwc/seeds" && '
                                 f'cat > "{seed_path}"',
                     input_text=seed_prompt, what="seed staging")
        claude_cmd += f' "$(cat "{seed_path}")"'
    inner_parts.append(claude_cmd)
    inner = " && ".join(inner_parts)

    tmux_cmd = f"tmux new-session -A -s {_tmux_name(task)} {shlex.quote(inner)}"
    command = f"ssh -t {shlex.quote(ssh_target)} {shlex.quote(tmux_cmd)}"
    return mode, command


def build_command(*, harness, session_id, resume, cwd, seed_prompt=None,
                  model=None, title=None, dry_run=False, effort=None):
    """Return (mode, launch_command, session_id, session_tracked, needs_submit) for
    the task's harness. `session_id` in the result is the EFFECTIVE id (opencode mints
    its own on a fresh spawn — record that one), or None for untracked harnesses.
    `needs_submit` is True when the harness only PRE-FILLS the seed and spawn() must
    press enter for it (see _BUILDERS)."""
    if harness not in _BUILDERS:
        fail(f"unknown harness {harness!r} — known: {', '.join(sorted(_BUILDERS))}")
    builder, session_tracked, needs_submit = _BUILDERS[harness]
    kwargs = dict(session_id=session_id, resume=resume, cwd=cwd,
                  seed_prompt=seed_prompt, model=model)
    if harness == "claude":
        kwargs.update(title=title)
    elif harness in ("opencode", "codex"):
        kwargs.update(title=title, dry_run=dry_run)
        if harness == "codex":
            kwargs["effort"] = effort
    elif harness in ("agy", "cursor-agent"):
        kwargs.update(dry_run=dry_run)
    mode, args, effective_id = builder(**kwargs)
    inner = f"cd {shlex.quote(cwd)} && {shlex.join(args)}"
    # Only type when there IS a seed and the harness can't carry it on the CLI.
    return mode, inner, effective_id, session_tracked, bool(seed_prompt) and needs_submit


_TYPE_DOMAIN = {
    "pr-review": "code-review",
    "jira": "implementation",
    "build-or-feature-work": "implementation",
    "slack": "ops-comms",
    "research": "research-writing",
    "investigation": "research-writing",
}


def _unrouted_error(task_type: str, task_id: str) -> None:
    """Emit the route template and exit nonzero — the unfilled template the
    coordinator pastes, fills in the judgment flags, and runs."""
    domain = _TYPE_DOMAIN.get(task_type, "implementation")
    fail(
        f"task {task_id!r} has no routing — no task profile and no pinned "
        f"harness/model.\n"
        f"\n"
        f"Save the task profile (spawn routes it with live quota):\n"
        f"\n"
        f"  pwc route --task {task_id} --domain {domain} --reasoning <1-5>"
        f" --verifiability <1-5> --risk none --save\n"
        f"\n"
        f"and re-run this spawn command. To pin one harness instead (rare):\n"
        f"\n"
        f"  pwc update-task --task {task_id} --harness <h> --model <m>\n"
        f"\n"
        f"\n"
        f"to override routing manually (rare): "
        f"pass --force-model --force-reason \"<why>\" --harness <h> --model <m>"
    )


def _load_task_row(workspace_root, task_id):
    """Fetch one task row through the workspace's configured store.

    Local store: direct sqlite read (as before). Hub store: `detail` via
    hub_client — spawn must work identically against both backends
    (regression 2026-07-16: hub-backed workspaces made every spawn crash).
    Returns a plain dict, or None if the task doesn't exist.
    """
    from _common import store_config
    store = store_config(workspace_root)
    if store.get("store") == "hub":
        import hub_client
        detail = hub_client.call("detail", {"task": task_id}, store)
        return detail.get("task") if isinstance(detail, dict) else None
    import pwc_db
    conn = pwc_db.connect(workspace_root)
    row = conn.execute(
        "SELECT * FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()
    return dict(row) if row is not None else None


def _log_task_event(workspace_root, task_id, kind, detail_text,
                    source="coordinator"):
    """Append an event to a task through the workspace's configured store."""
    from _common import store_config
    store = store_config(workspace_root)
    if store.get("store") == "hub":
        import hub_client
        hub_client.call("log-event", {
            "task": task_id, "source": source,
            "kind": kind, "detail": detail_text,
        }, store)
        return
    import pwc_db
    conn = pwc_db.connect(workspace_root)
    with conn:
        ts = now_iso()
        conn.execute(
            "INSERT INTO events (task_id, at, source, kind, detail) "
            "VALUES (?,?,?,?,?)",
            (task_id, ts, source, kind, detail_text),
        )
        conn.execute(
            "UPDATE tasks SET last_event_at = ? WHERE id = ?", (ts, task_id),
        )


def _store_call(workspace_root, op, payload, local):
    """Run a read op through the hub, or `local(conn)` against the sqlite store."""
    from _common import store_config
    store = store_config(workspace_root)
    if store.get("store") == "hub":
        import hub_client
        return hub_client.call(op, payload, store)
    import pwc_db
    return local(pwc_db.connect(workspace_root))


def _task_events(workspace_root, task_id) -> list[dict]:
    rows = _store_call(
        workspace_root, "events", {"task": task_id},
        lambda conn: [dict(r) for r in conn.execute(
            "SELECT at, source, kind, detail FROM events WHERE task_id = ? "
            "ORDER BY at, id", (task_id,)).fetchall()])
    return rows if isinstance(rows, list) else []


def _task_sessions(workspace_root, task_id) -> list[dict]:
    rows = _store_call(
        workspace_root, "sessions", {"task": task_id},
        lambda conn: [dict(r) for r in conn.execute(
            "SELECT session_id, harness, model, started_at FROM task_sessions "
            "WHERE task_id = ? ORDER BY started_at, session_id",
            (task_id,)).fetchall()])
    return rows if isinstance(rows, list) else []


PROFILE_EVENT = "route-profile"


def latest_profile(events: list[dict]) -> dict | None:
    """The task profile from the newest `route-profile` event, or None."""
    import json as _json
    for ev in reversed(events):
        if ev.get("kind") == PROFILE_EVENT:
            try:
                profile = _json.loads(ev.get("detail") or "")
            except ValueError:
                continue
            if isinstance(profile, dict):
                return profile
    return None


def runner_from_detail(detail: str | None) -> tuple[str, str] | None:
    """Pull `harness, model` out of one timeline line, or None.

    Spawn writes either of these:
      FORCED model claude/sonnet over routed None/None: <why>
      cursor-agent/claude-sonnet-5-5-high — <why>
    The model can itself contain slashes, so the split is on the first slash.
    """
    text = (detail or "").strip()
    forced = re.match(r"^FORCED model (.+) over routed\b", text)
    if forced:
        harness, sep, model = forced.group(1).partition("/")
        if sep and harness and model and " " not in harness:
            return harness, model
    routed = re.match(r"^(.+?) — ", text)
    if routed and "/" in routed.group(1):
        harness, sep, model = routed.group(1).partition("/")
        if sep and harness and model and " " not in harness:
            return harness, model
    return None


def routed_detail(decision: dict) -> str:
    """The `routed` event line. Effort sits after the dash so `harness/model`
    stays the first token and `runner_from_detail` can still parse it."""
    why = decision.get("why") or ""
    if decision.get("effort"):
        why = f"effort={decision['effort']}; {why}" if why else f"effort={decision['effort']}"
    return f"{decision['harness']}/{decision['model']} — {why}"


def effort_for(harness: str | None, model: str | None) -> str | None:
    """The model's launch effort from the merged table, or None.

    A missing table must not stop a pinned spawn: the flag is omitted and the
    harness keeps its own default.
    """
    if not harness or not model:
        return None
    import models as models_mod
    try:
        rows = models_mod.table().get("models") or []
    except SystemExit:
        return None
    for row in rows:
        if row.get("harness") == harness and row.get("model") == model:
            value = row.get("effort")
            if isinstance(value, str) and value.strip():
                return value.strip()
            return None
    return None


def runner_from_events(events: list[dict]) -> tuple[str, str] | None:
    """The harness that actually ran, from the timeline.

    A FORCED note wins over a routed event: the force is the harness that
    launched, and the routed line is the choice it replaced. Newest of each.
    """
    forced = None
    routed = None
    for ev in reversed(events or []):
        detail = ev.get("detail")
        if forced is None and (detail or "").startswith("FORCED model "):
            forced = runner_from_detail(detail)
        elif routed is None and ev.get("kind") == "routed":
            routed = runner_from_detail(detail)
    return forced or routed


def resolve_routing(args, task_row, workspace_root):
    """Return (harness, model) for the worker, or fail with an actionable error.

    The order, first match wins:
      1. FORCE: --force-model + --force-reason + --harness + --model, logged as an
         audit event.
      2. RESUME: the harness and model that ran that session (task_sessions). A
         resume continues a context, so it never moves to another harness.
      3. PIN: a harness/model stored on the task. Tasks queued before spawn-time
         routing carry their old queue-time route here, and it still applies.
      4. ROUTE NOW: the task's latest `route-profile` event goes through
         `pwc route` with live quota, and the decision is logged as a `routed`
         event. This is the normal path for new tasks.
    """
    task_harness = task_row["harness"]
    task_model = task_row["model"]
    task_type = task_row["type"]
    task_id = task_row["id"]

    if args.force_model:
        if not args.force_reason:
            fail("--force-reason is required with --force-model "
                 "(explain why the override is necessary)")
        if not args.harness or not args.model:
            fail("--harness AND --model are both required with --force-model")

        _log_task_event(
            workspace_root, task_id, "note",
            f"FORCED model {args.harness}/{args.model} "
            f"over routed {task_harness}/{task_model}: {args.force_reason}",
        )
        return args.harness, args.model

    if args.harness or args.model:
        fail("--harness and --model require --force-model + --force-reason "
             "to override routing. Run `pwc route` to set routing normally, "
             "or add --force-model --force-reason \"<why>\" to override.")

    if args.resume and args.session_id:
        ran = next((s for s in _task_sessions(workspace_root, task_id)
                    if s.get("session_id") == args.session_id), None)
        if ran and ran.get("harness"):
            return ran["harness"], ran.get("model")
        # set-session used to store a null harness when the caller omitted it
        # (and a conflict refresh did not fill it in). The timeline still says
        # what ran: a FORCED model note, or the routed event.
        inferred = runner_from_events(_task_events(workspace_root, task_id))
        if inferred:
            return inferred

    if task_harness and task_model:
        return task_harness, task_model

    if args.resume:
        fail(f"--resume: cannot tell which harness ran session {args.session_id} "
             f"of task {task_id!r} (no task_sessions row and no pin). A resume must "
             f"use the session's own harness. Pass --force-model --force-reason "
             f"\"<why>\" --harness <h> --model <m> with the harness that ran it.")

    profile = latest_profile(_task_events(workspace_root, task_id))
    if profile is None:
        _unrouted_error(task_type, task_id)

    import route as route_mod
    decision = route_mod.decide({**profile, "task_id": task_id},
                                workspace_root=workspace_root)
    if not args.dry_run:
        _log_task_event(workspace_root, task_id, "routed",
                        routed_detail(decision))
    args._route_decision = decision
    return decision["harness"], decision["model"]


def _seed_mentions_skill(seed_prompt: str | None, skill: str) -> bool:
    """Match a standalone skill name, with or without its command slash."""
    name = skill.lstrip("/")
    pattern = rf"(?<![\w-])/?{re.escape(name)}(?![\w-])"
    return re.search(pattern, seed_prompt or "", flags=re.IGNORECASE) is not None


SKILL_EVENT = "skill"


def _clean_skill_names(names: list[str]) -> list[str]:
    """Drop blanks and a leading slash so `/name` and `name` are one skill."""
    cleaned = []
    for name in names:
        skill = name.strip().lstrip("/")
        if skill:
            cleaned.append(skill)
    return cleaned


def _parse_skill_event_detail(detail: str | None, task_id: str) -> list[str] | None:
    """Skills named by one `skill` event.

    The detail is one skill name, or a JSON list of skill names. None means the
    event names nothing, so the caller falls back to the type map. A detail that
    starts with `[` but is not a JSON list of strings is an error: a bad event
    must not be read as a skill name.
    """
    text = (detail or "").strip()
    if not text:
        return None
    if text.startswith("["):
        import json as _json
        try:
            parsed = _json.loads(text)
        except ValueError:
            fail(
                f"task {task_id!r} has a skill event with malformed JSON: {text}. "
                "Use one skill name, or a JSON list of skill names."
            )
        if (not isinstance(parsed, list)
                or not all(isinstance(item, str) for item in parsed)):
            fail(
                f"task {task_id!r} has a skill event whose JSON is not a list of "
                f"skill names: {text}."
            )
        return _clean_skill_names(parsed) or None
    return _clean_skill_names([text]) or None


def stored_skills_from_events(events: list[dict], task_id: str) -> list[str] | None:
    """Skills from the newest `skill` event, or None when the task has none.

    None means "fall back to the type map". The newest event wins, so a later
    log replaces an earlier choice.
    """
    for ev in reversed(events):
        if ev.get("kind") != SKILL_EVENT:
            continue
        return _parse_skill_event_detail(ev.get("detail"), task_id)
    return None




def seed_preamble(path=None):
    """The user's fixed seed preamble (<config dir>/seed-preamble.md), or "".
    Opt-in per user: PWC ships no preamble, so other users see no change."""
    if path is None:
        base = os.environ.get("PWC_CONFIG_DIR") or Path.home() / ".config" / "pwc"
        path = Path(base) / "seed-preamble.md"
    path = Path(path)
    try:
        text = path.read_text().strip()
    except OSError:
        return ""
    return text + "\n\n" if text else ""


def with_seed_preamble(seed_prompt, path=None):
    """Prefix every seed (fresh or resume follow-up) with the user's preamble.
    A coordinator-written seed can forget a standing rule; this file cannot.
    Idempotent, so a seed that already carries it is left alone."""
    pre = seed_preamble(path)
    if not seed_prompt or not pre or seed_prompt.startswith(pre):
        return seed_prompt
    return pre + seed_prompt


def enforce_skill_hints(args, task_row, workspace_root, seed_prompt) -> None:
    """Refuse a fresh seed that silently omits the skill that owns the task.

    A `skill` event stored at queue time wins. It names the skill when the task
    type is too broad to decide. With no such event, the type's skill_hints
    apply, as before.
    """
    if args.resume:
        return

    task_id = task_row["id"]
    stored = stored_skills_from_events(_task_events(workspace_root, task_id), task_id)
    if stored is not None:
        skills = stored
        label = "stored skill(s)"
    else:
        import sources
        skills = sources.skill_hints_for_type(workspace_root, task_row["type"])
        label = "configured skill hint(s)"

    missing = [skill for skill in skills
               if not _seed_mentions_skill(seed_prompt, skill)]
    if not missing:
        return

    missing_text = ", ".join(missing)
    if args.skip_skill_hint:
        if not args.skip_skill_reason:
            fail("--skip-skill-reason is required with --skip-skill-hint "
                 "(explain why the configured skill handoff is being skipped)")
        _log_task_event(
            workspace_root, task_id, "note",
            f"SKIPPED {label} {missing_text} in fresh seed: "
            f"{args.skip_skill_reason}",
        )
        return

    fail(
        f"fresh seed for task {task_id!r} omits {label}: {missing_text}.\n"
        "Include each skill in the seed (with or without a leading `/`) and "
        "re-run, or pass --skip-skill-hint --skip-skill-reason \"<why>\" "
        "to override."
    )


# Tails that mark "the shell is sitting at an interactive prompt" on the last
# non-empty screen line — the fallback readiness signal when iTerm2 shell
# integration isn't installed in the worker's shell.
_PROMPT_TAILS = ("❯", "➜", "$", "%", ">")


async def _wait_for_shell_prompt(iterm2, connection, session, timeout=15.0):
    """Wait until the tab's shell is at an interactive prompt before typing.

    Typing into the TTY while the shell is still starting up goes through the
    kernel's canonical-mode line discipline, which caps a single input line at
    MAX_CANON (1024 bytes on macOS) and silently drops the rest — so a long
    launch command sent too early arrives truncated, leaving a broken command
    sitting unexecuted at the prompt (observed 2026-07-13: a ~1.4KB codex seed
    cut mid-quote). Once the shell's line editor owns the TTY (raw mode), the
    cap no longer applies.

    Readiness signals, polled together every 200ms:
    - iTerm2 shell integration's prompt record (exact, when installed);
    - fallback: the last non-empty screen line looks like a prompt.
    On timeout, proceed anyway (the pre-guard behavior) and report it.
    Returns "shell-integration" | "screen" | "timeout" for placement.
    """
    import asyncio

    loop = asyncio.get_event_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        try:
            if await iterm2.async_get_last_prompt(connection, session.session_id):
                return "shell-integration"
        except Exception:  # noqa: BLE001 — no integration / transient API error
            pass
        try:
            contents = await session.async_get_screen_contents()
            last = ""
            for i in range(contents.number_of_lines):
                line = contents.line(i).string.rstrip()
                if line:
                    last = line
            if last.endswith(_PROMPT_TAILS):
                return "screen"
        except Exception:  # noqa: BLE001 — screen read is best-effort
            pass
        await asyncio.sleep(0.2)
    return "timeout"


def spawn(*, cwd, command, seed_in_command=False, title=None, needs_submit=False,
          typed_seed=None, workspace_root=None):
    """Open the worker in a new iTerm2 tab in the workspace's tab group.

    Returns placement. Each worker gets its own full-width tab (switchable with
    Cmd-1/2/...), leaving the coordinator's tab untouched. The tab is created in
    the window that already holds that workspace's group, or in the current
    window when the group does not exist yet, and then added to the group.
    Grouping is best-effort: an iTerm2 older than 3.7.4 still gets the tab.

    The new tab opens **in the background**. The user's previously-active tab is
    restored right after the new tab is created, so spawning workers doesn't
    yank the user out of whatever they were doing. `async_send_text` targets the
    worker's session object directly (not "the active session"), so the launch
    command is still delivered to the backgrounded worker correctly.

    The seed is no longer typed into the input box. It rides in `command` as
    claude's positional prompt (see `build_claude_command`), so claude auto-submits
    it on startup — reliable, with no TUI timing race. All this function does is run
    `command` in the tab's shell. The old screen-scrape-then-type path (poll for
    claude's footer markers, type the seed un-submitted, and on a slow start give up
    with `seed: "not-typed"` forcing a manual paste) is gone.

    `placement["seed"]` reports "submitted" (seed baked into the launch command and
    auto-submitted) or "skipped" (no seed — e.g. a resume). `seed_in_command` tells
    which.
    """
    try:
        import iterm2  # lazy: non-spawn use of this module shouldn't need it
    except ImportError:
        fail("iterm2 module not installed — run `pip install 'iterm2>=2.24'`")

    placement = {}

    async def _main(connection):
        app = await iterm2.async_get_app(connection)
        window = app.current_terminal_window
        if window is None:
            fail("no active iTerm2 window to open a tab in")

        import iterm_groups
        grouped = bool(workspace_root) and iterm_groups.tab_groups_supported(connection)
        target = window
        if grouped:
            target = await iterm_groups.window_for_workspace(
                app, workspace_root, window)
        # A group in another window means the new tab is born there. Bringing
        # the original window forward on restore puts the user back if that
        # create still stole focus. Same-window creates leave the window put.
        opened_elsewhere = not iterm_groups.same_window(target, window)

        # Remember the user's currently-active tab BEFORE creating the new one so we
        # can restore focus to it after. `select=False` asks iTerm2 not to focus the
        # new tab; builds that ignore the field still switch focus.
        original_tab = window.current_tab

        # Open a normal interactive shell tab (NOT command=...). Interactive claude
        # needs a real TTY; launching it as the tab's program via command= gives it
        # no interactive terminal and it exits instantly (closing the tab). Instead
        # we type the launch command into a real shell, so claude runs with a TTY.
        tab = await iterm_groups.create_background_tab(target)
        placement["tab"] = True
        if tab is None:
            return
        if title:
            try:
                await tab.async_set_title(title)
            except Exception:  # noqa: BLE001 — title is cosmetic, never fatal
                pass
        if grouped:
            try:
                status = await iterm_groups.ensure_member(
                    app, tab, workspace_root, connection)
            except Exception as exc:  # noqa: BLE001 — the tab exists; grouping is extra
                status = f"skipped: {type(exc).__name__}: {exc}"
            placement["tab_group_status"] = status
            if status in ("created", "joined", "already"):
                placement["tab_group"] = iterm_groups.group_name(workspace_root)
            elif str(status).startswith("skipped"):
                print(f"pwc spawn: tab group skipped ({status})", file=sys.stderr)
            fresh = app.get_tab_by_id(tab.tab_id)
            if fresh is not None and fresh.current_session is not None:
                tab = fresh
        session = tab.current_session
        placement["iterm_session_id"] = session.session_id if session else None
        if session is None:
            return

        # Restore focus to whatever tab the user was on. Safe to do BEFORE typing the
        # launch command below: `async_send_text` targets the session object
        # directly, not "the active session," so the worker tab can sit in the
        # background and still receive its launch command correctly.
        # Same-window restores keep the window where it was. A tab opened in the
        # group's window brings the original window back if focus moved there.
        if original_tab is not None and original_tab is not tab:
            try:
                await original_tab.async_activate(order_window_front=opened_elsewhere)
                placement["focus_restored"] = True
            except Exception:  # noqa: BLE001 — focus restore is best-effort, never fatal
                placement["focus_restored"] = False

        # Wait for the shell to reach its prompt before typing — sending while
        # the shell is still starting goes through the TTY's canonical-mode
        # line buffer, which truncates the command at 1024 bytes (MAX_CANON).
        # Done after the focus restore so the user isn't parked on the new tab
        # while we wait. On "timeout" we type anyway (pre-guard behavior).
        placement["shell_ready"] = await _wait_for_shell_prompt(
            iterm2, connection, session)

        # Launch claude in the new shell. The seed (if any) is already part of
        # `command` as claude's positional prompt, so claude auto-submits it on
        # startup — nothing more to type.
        await session.async_send_text(command + "\r")
        placement["seed"] = "submitted" if seed_in_command else "skipped"

        # Harnesses whose CLI cannot carry the seed (opencode) get it TYPED into
        # their TUI once it has drawn. `--prompt` does not work for this: verified
        # live 2026-07-13 that it leaves the composer empty and the worker idle at
        # $0.00. Typing into the session is the same mechanism the claude path
        # already trusts, and it is the only one observed to actually land.
        #
        # We poll for the TUI's own chrome rather than sleeping a fixed time: the
        # shell prompt appearing is NOT enough (the harness may still be booting, and
        # text sent then lands in the shell, not the app — which is exactly the
        # failure we're fixing).
        if needs_submit and typed_seed:
            import asyncio
            loop = asyncio.get_event_loop()
            deadline = loop.time() + 45
            drawn = False
            while loop.time() < deadline:
                await asyncio.sleep(0.5)
                try:
                    contents = await session.async_get_screen_contents()
                    screen = "\n".join(
                        contents.line(i).string
                        for i in range(contents.number_of_lines))
                except Exception:  # noqa: BLE001 — screen read is best-effort
                    continue
                # opencode's TUI paints its model/agent banner ("Build · <model>")
                # and a box-drawn composer. Either is proof the app owns the TTY.
                if "Build ·" in screen or "┃" in screen or "▀▀▀" in screen:
                    drawn = True
                    break
            if drawn:
                await asyncio.sleep(0.6)  # let the composer take focus
                await session.async_send_text(typed_seed)
                await asyncio.sleep(0.3)
                await session.async_send_text("\r")
            placement["seed"] = "typed" if drawn else "not-typed"
            placement["tui_drawn"] = drawn

    try:
        iterm2.run_until_complete(_main)
    except Exception as e:  # noqa: BLE001
        fail(
            "could not reach iTerm2's Python API "
            "(is iTerm2 running with the API enabled in "
            f"Preferences -> General -> Magic?): {type(e).__name__}: {e}"
        )
    return placement


# ── Orca launcher ─────────────────────────────────────────────────────────────
#
# Orca (stablyai/orca) is an alternative to iTerm2 as the place where a worker
# runs. Its desktop app shows the sessions, and its phone app reaches every
# harness, not only Claude. See docs/orchestrator-comparison.md.
#
# PWC still builds the launch command, so routing, session ids, resume and cost
# tracking do not change. Orca only hosts the terminal: `orca terminal create`
# opens a tab in an Orca workspace and runs the command there.

LAUNCHERS = ("iterm2", "orca", "t3")


def workspace_launcher(workspace_root: str) -> str:
    """The workspace's default launcher, from <workspace>/.pwc/launcher.json.

    The file holds {"launcher": "iterm2" | "orca" | "t3"}. An absent file means iterm2,
    so every workspace keeps today's behaviour until it opts in.
    """
    path = Path(workspace_root) / ".pwc" / "launcher.json"
    if not path.is_file():
        return "iterm2"
    try:
        value = json.loads(path.read_text()).get("launcher", "iterm2")
    except (OSError, ValueError, AttributeError) as e:
        fail(f"cannot read {path}: {e}")
    if value not in LAUNCHERS:
        fail(f"{path}: launcher must be one of {', '.join(LAUNCHERS)}, got {value!r}")
    return value


def _orca(args: list[str], *, what: str) -> dict:
    """Run one `orca … --json` command and return its `result`, or fail."""
    if shutil.which("orca") is None:
        fail("the orca CLI is not installed (brew install --cask stablyai/orca/orca)")
    proc = subprocess.run(["orca", *args, "--json"], capture_output=True, text=True)
    try:
        reply = json.loads(proc.stdout)
    except ValueError:
        fail(f"orca {what} failed: {(proc.stderr or proc.stdout).strip()[:400]}")
    if not reply.get("ok"):
        err = reply.get("error") or {}
        fail(f"orca {what} failed: {err.get('message') or err}")
    return reply.get("result") or {}


def orca_workspace_for(cwd: str) -> str:
    """The path of the Orca workspace that contains `cwd`.

    Orca opens terminals only inside a workspace it knows: a git project, a
    worktree, or a folder workspace. This walks up from `cwd` and returns the
    first directory that Orca knows. The launch command still starts with
    `cd <cwd>`, so the worker runs in `cwd` itself.

    PWC does not register new projects by itself, because they appear in
    Shreyans' Orca sidebar. It fails and says how to add one.
    """
    probe = Path(cwd)
    for candidate in (probe, *probe.parents):
        proc = subprocess.run(
            ["orca", "worktree", "show", "--worktree", f"path:{candidate}", "--json"],
            capture_output=True, text=True)
        try:
            if json.loads(proc.stdout).get("ok"):
                return str(candidate)
        except ValueError:
            pass
    fail(f"no Orca workspace contains {cwd}. Add the repository or folder in "
         f"Orca first (in the app, or `orca repo add <dir>`, or "
         f"`orca repo add --kind folder <dir>`), then spawn again.")


def spawn_orca(*, cwd, command, seed_in_command=False, title=None):
    """Open the worker in a new Orca terminal tab. Returns placement.

    The launch command goes into a small script file, and Orca runs only
    `sh <file>`. The reason: Orca types `--command` into the tab's shell, and a
    seed prompt is often several KB long. A terminal line buffer can cut long
    typed input at 1024 bytes (the iTerm2 path had this bug, see
    _wait_for_shell_prompt). The script deletes itself when it starts.

    The tab opens in the background (no --focus), as the iTerm2 tabs do.
    """
    if shutil.which("orca") is None:
        fail("the orca CLI is not installed (brew install --cask stablyai/orca/orca)")
    workspace = orca_workspace_for(cwd)
    launch_dir = Path.home() / ".pwc" / "launch"
    launch_dir.mkdir(parents=True, exist_ok=True)
    script = launch_dir / f"{uuid.uuid4()}.sh"
    script.write_text(f'rm -f "$0"\n{command}\n')
    args = ["terminal", "create", "--worktree", f"path:{workspace}",
            "--command", f"sh {shlex.quote(str(script))}"]
    if title:
        args += ["--title", title]
    result = _orca(args, what="terminal create")
    terminal = result.get("terminal") or result
    return {
        "launcher": "orca",
        "orca_workspace": workspace,
        "orca_terminal": terminal.get("handle"),
        "orca_tab": terminal.get("tabId"),
        "seed": "submitted" if seed_in_command else "skipped",
    }


# ── T3 Code launcher ──────────────────────────────────────────────────────────
#
# T3 Code (pingdotgg/t3code) runs each harness through its own interface
# (`codex app-server`, the Claude Agent SDK, the Cursor SDK) and shows the work
# as a chat thread in its desktop, web and phone apps. There is no terminal.
# So PWC does not build a launch command here. It asks the running T3 server to
# start a thread: `t3 thread start <cwd> - --provider … --model …`, with the
# seed prompt on stdin.
#
# When the model table has an effort, the start command also gets
# `--option <id>=<level>` (t3_effort_plan), if this t3 build has that flag.
#
# PWC records the worker as `t3:<thread id>`. The thread id is not a process,
# so `pwc worker-status` asks `t3 thread show` instead of pgrep. A settled
# thread is not running; a pending request is waiting on the user. A resume
# sends the new seed into the same thread (`t3 thread send`).
#
# On `pwc done` the worker settles its own thread. The t3 CLI has no settle
# command, so the worker calls the T3 tool `t3_thread_organize` with action
# `settle` (see T3_ON_DONE). A settled thread stays in the settled shelf, and
# search can still find it. Do not archive it: an archived thread leaves the
# sidebar and search, and a later unarchive does not put it back in an open
# window.

T3_PREFIX = "t3:"

# What /pwc-done does with the worker's T3 thread. The CLI cannot do it.
# `done.py` copies this into the JSON field `t3`, and the worker performs it.
T3_ON_DONE = "settle"

# PWC harness -> T3 provider instance id. T3's default instance id is the
# driver name (packages/contracts/src/providerInstance.ts).
T3_PROVIDERS = {
    "claude": "claudeAgent",
    "codex": "codex",
    "cursor-agent": "cursor",
    "opencode": "opencode",
    "grok": "grok",
    "agy": "antigravity",
}

# T3 provider instance id -> the model option that holds the reasoning level.
# `t3 thread start --option <id>=<value>` writes it into the launch's
# modelSelection.options (t3code PR 23932, in nightly builds from 17.11.2026,
# not in stable v0.1.10). Cursor is not here: its option id depends on the
# model (`reasoning_effort` for grok-4.7, `effort` for others).
T3_EFFORT_OPTION = {
    "claudeAgent": "effort",
    "codex": "reasoningEffort",
    "grok": "reasoningEffort",
    "opencode": "variant",
}


def t3_has_option_flag() -> bool:
    """True when the installed `t3 thread start` accepts `--option`. The help
    text decides, so PWC works on every t3 build and uses the flag as soon as
    a build has it. A missing t3 or a failed help call counts as False."""
    if shutil.which("t3") is None:
        return False
    proc = subprocess.run(["t3", "thread", "start", "--help"],
                          capture_output=True, text=True)
    return proc.returncode == 0 and "--option" in proc.stdout


def t3_effort_plan(harness: str, effort: str | None, *, resume: bool = False,
                   has_flag: bool | None = None) -> dict:
    """What the T3 launch does with the model table's effort.

    Returns {"args": [...]} when `thread start` must carry `--option`, plus the
    JSON fields to report: `effort_applied` and `t3_option`, or
    `effort_not_applied` and `effort_not_applied_reason`. `has_flag` is for
    tests; None asks the installed t3."""
    if not effort:
        return {"args": []}
    if resume:
        # A resumed thread keeps its stored model selection, effort included.
        return {"args": [], "effort_not_applied": effort,
                "effort_not_applied_reason": "a resume keeps the thread's own effort"}
    provider = T3_PROVIDERS.get(harness)
    option = T3_EFFORT_OPTION.get(provider or "")
    if option is None:
        return {"args": [], "effort_not_applied": effort,
                "effort_not_applied_reason":
                    f"no known T3 effort option for the {provider or harness!r} provider"}
    if harness == "codex" and effort not in CODEX_REASONING_EFFORTS:
        fail(f"codex effort {effort!r} is not one of "
             f"{', '.join(CODEX_REASONING_EFFORTS)} "
             f"(change it with `pwc models set-effort`)")
    if has_flag is None:
        has_flag = t3_has_option_flag()
    if not has_flag:
        return {"args": [], "effort_not_applied": effort,
                "effort_not_applied_reason":
                    "this t3 has no `thread start --option` flag "
                    "(stable v0.1.10 lacks it; nightly 17.11.2026 and later has it)"}
    return {"args": ["--option", f"{option}={effort}"],
            "effort_applied": effort, "t3_option": f"{option}={effort}"}


def _t3(args: list[str], *, what: str, stdin: str | None = None) -> str:
    """Run one `t3 …` command and return its stdout, or fail."""
    if shutil.which("t3") is None:
        fail("the t3 CLI is not installed (curl -fsSL https://t3.codes/install.sh | sh)")
    proc = subprocess.run(["t3", *args], input=stdin, capture_output=True, text=True)
    if proc.returncode != 0:
        lines = [l for l in (proc.stderr or proc.stdout).splitlines()
                 if not l.lstrip().startswith("at ")]
        fail(f"t3 {what} failed: {' '.join(lines).strip()[:400]}")
    return proc.stdout


def t3_model(harness: str, model: str | None) -> str | None:
    """T3's model slug for a PWC model. Claude needs a mapping: PWC routes to
    the aliases `opus`, `sonnet`, `haiku` and `fable`, and T3 wants a full id
    such as `claude-sonnet-5-5`. The current id comes from T3's own model
    manifest. Cursor drops the effort suffix (see below). Other harnesses use
    the same names in PWC and in T3."""
    if model and harness == "cursor-agent":
        # The cursor-agent CLI puts the effort into the name (`grok-4.7-high`).
        # The Cursor SDK that T3 uses wants the bare model (`grok-4.7`).
        return re.sub(r"-(low|medium|high|xhigh|max|thinking)$", "", model)
    if not model or harness != "claude" or model.startswith("claude-"):
        return model
    manifest = Path.home() / ".t3" / "userdata" / "model-manifest.json"
    try:
        current = json.loads(manifest.read_text())["manifest"]["currentModels"]["claudeAgent"]
    except (OSError, ValueError, KeyError):
        current = []
    for slug in current:
        if f"-{model}-" in slug or slug.endswith(f"-{model}"):
            return slug
    fail(f"no T3 Claude model matches the PWC alias {model!r} "
         f"(T3 lists: {', '.join(current) or 'nothing'})")


def t3_imported_thread(harness: str, session_id: str) -> str | None:
    """The T3 thread that T3's import made from a harness session, or None.
    T3 names an imported thread `import:<provider>:<native session id>`, so the
    task's old session id finds it without a lookup table."""
    session_id = (session_id or "").strip()
    if not session_id or shutil.which("t3") is None:
        return None
    # The routed harness first; a resume can route to another harness than the
    # one that ran the old session, and the old session decides the thread.
    first = T3_PROVIDERS.get(harness)
    providers = [first] if first else []
    providers += [p for p in T3_PROVIDERS.values() if p != first]
    for provider in providers:
        thread = f"import:{provider}:{session_id}"
        proc = subprocess.run(["t3", "thread", "show", thread, "--json", "--messages", "0"],
                              capture_output=True, text=True)
        if proc.returncode == 0:
            return thread
    return None


def ensure_t3_project(cwd: str) -> bool:
    """Make `cwd` a T3 project, so the thread runs in that folder. T3 runs a
    thread in its project's root, so a parent-folder project is not enough.
    Returns True when this call added the project."""
    if shutil.which("t3") is None:
        fail("the t3 CLI is not installed (curl -fsSL https://t3.codes/install.sh | sh)")
    proc = subprocess.run(["t3", "project", "add", cwd], capture_output=True, text=True)
    if proc.returncode == 0:
        return True
    if "ProjectAlreadyExistsError" in (proc.stderr + proc.stdout):
        return False
    fail(f"t3 project add {cwd} failed: {(proc.stderr or proc.stdout).strip()[:400]}")


def spawn_t3(*, cwd, harness, model, seed_prompt, title, resume_thread=None,
             effort_args=None):
    """Start (or resume) the worker as a T3 Code thread. Returns placement."""
    if not seed_prompt:
        fail("the t3 launcher needs a seed prompt: a T3 thread starts with a message")
    if resume_thread:
        _t3(["thread", "send", resume_thread, "-"], what="thread send", stdin=seed_prompt)
        return {"launcher": "t3", "t3_thread": resume_thread, "seed": "submitted",
                "session_id": T3_PREFIX + resume_thread}
    provider = T3_PROVIDERS.get(harness)
    if provider is None:
        fail(f"the t3 launcher has no provider for the {harness!r} harness")
    added = ensure_t3_project(cwd)
    args = ["thread", "start", cwd, "-", "--json"]
    if title:
        args += ["--title", title]
    slug = t3_model(harness, model)
    if slug:
        args += ["--provider", provider, "--model", slug]
        # `--option` needs --provider and --model, so it only goes with them.
        args += effort_args or []
    out = _t3(args, what="thread start", stdin=seed_prompt)
    try:
        launched = json.loads(out)
    except ValueError:
        fail(f"t3 thread start returned no JSON: {out.strip()[:200]}")
    thread = launched.get("threadId")
    if not thread:
        fail(f"t3 thread start returned no thread id: {out.strip()[:200]}")
    return {
        "launcher": "t3",
        "t3_thread": thread,
        "t3_run": launched.get("runId"),
        "t3_provider": provider,
        "t3_model": slug,
        "t3_project_added": added,
        "seed": "submitted",
        "session_id": T3_PREFIX + thread,
    }


def register_t3_notify(thread_id: str, note: str) -> dict:
    """`--notify`: put a live worker thread on the t3-notify whitelist. The
    worker already runs, so a problem is reported and never fails the spawn."""
    try:
        proc = subprocess.run(["t3", "thread", "show", thread_id, "--json",
                               "--messages", "0"],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            reason = f"t3 thread show failed: {(proc.stderr or proc.stdout).strip()[:200]}"
        else:
            import t3_notify
            return {"notify": t3_notify.register_thread(thread_id, note)}
    except (OSError, subprocess.TimeoutExpired, SystemExit) as exc:
        reason = str(exc)
    print(f"pwc: WARNING — thread {thread_id} is not on the t3-notify whitelist: {reason}",
          file=sys.stderr)
    return {"notify": "failed", "notify_error": reason}


def main(argv=None):
    p = argparse.ArgumentParser(prog="spawn.py", description=__doc__)
    p.add_argument("--task", required=True)
    p.add_argument("--cwd", required=True)
    p.add_argument("--force-model", action="store_true",
                   help="override the task's routed harness/model "
                        "(requires --force-reason, --harness, --model)")
    p.add_argument("--force-reason", help="why the override is necessary")
    p.add_argument("--harness", help="harness override (requires --force-model)")
    p.add_argument("--model", help="model override (requires --force-model)")
    p.add_argument("--skip-skill-hint", action="store_true",
                   help="allow a fresh seed to omit configured skill hints "
                        "(requires --skip-skill-reason and logs an audit event)")
    p.add_argument("--skip-skill-reason",
                   help="why configured skill hints are omitted from the seed")
    p.add_argument("--ssh", help="run the worker on this remote host (ssh target) "
                                 "inside tmux; --cwd must be the REMOTE path. "
                                 "claude harness only for now.")
    p.add_argument("--runhost", help="display name of the remote host (recorded in "
                                     "the result; the task's runhost field)")
    p.add_argument("--local-root",
                   help="with --ssh: the LOCAL directory identifying the "
                        "workspace whose task store holds --task (defaults to "
                        "the current directory). --cwd is the REMOTE path and "
                        "cannot locate a local store.")
    p.add_argument("--session-id")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--prompt-file")
    p.add_argument("--prompt", help="seed prompt text, or '-' to read from stdin")
    p.add_argument("--name")
    p.add_argument("--notify", action="store_true",
                   help="t3 launcher only: add the worker thread to the t3-notify "
                        "whitelist, so it fires a webhook")
    p.add_argument("--dry-run", action="store_true",
                   help="print the command without opening a tab (for testing)")
    p.add_argument("--launcher", choices=LAUNCHERS,
                   help="where the worker runs: iterm2, orca or t3. Default: the "
                        "workspace's .pwc/launcher.json, else iterm2")
    args = p.parse_args(argv)

    cwd = str(Path(args.cwd).expanduser())
    if not args.ssh and not args.dry_run and not os.path.isdir(cwd):
        fail(f"--cwd does not exist: {cwd}")

    # Which directory identifies the workspace whose task store we read/write?
    #
    # For a LOCAL worker that is --cwd itself. For a REMOTE one it must NOT be:
    # --cwd is by design a path on the REMOTE host (see this module's docstring),
    # and remote paths are perfectly valid local path *shapes*, so resolving the
    # store from it fails in the worst possible way — find_workspace_root() finds
    # no .pwc up a tree that doesn't exist locally, falls back to the path itself,
    # store_config() then sees no store.json there and defaults to {"store":
    # "local"}, and a HUB-backed workspace is silently read as a local sqlite file
    # that isn't there. That is the 2026-08-07 bug: hub + --ssh, the exact combo
    # the Mac mini runs on, could not spawn at all.
    #
    # So for a remote worker the store is resolved from the LOCAL invocation
    # directory (--local-root to be explicit, else the cwd we were run from). The
    # coordinator always runs inside the workspace it is dispatching for.
    if args.ssh:
        root_hint = str(Path(args.local_root).expanduser()) if args.local_root \
            else os.getcwd()
    else:
        root_hint = cwd
    workspace_root = str(find_workspace_root(root_hint))
    task_row = _load_task_row(workspace_root, args.task)
    if task_row is None:
        fail(f"no task {args.task!r} in workspace {workspace_root}")
    if args.resume and not args.session_id:
        args.session_id = task_row.get("session_id")
        if not args.session_id:
            fail(f"--resume: task {args.task!r} has no recorded session; "
                 "pass --session-id or start a new worker without --resume")

    seed_prompt = None
    if args.prompt_file:
        seed_prompt = Path(args.prompt_file).read_text()
    elif args.prompt == "-":
        seed_prompt = sys.stdin.read()
    elif args.prompt:
        seed_prompt = args.prompt

    enforce_skill_hints(args, task_row, workspace_root, seed_prompt)
    seed_prompt = with_seed_preamble(seed_prompt)
    if not args.dry_run:
        # First spawn of the day: update harnesses and the model list BEFORE
        # routing, so the route sees today's models. Never blocks the spawn.
        import maintain
        maintain.run_if_due()
    harness, model = resolve_routing(args, task_row, workspace_root)
    effort = effort_for(harness, model)

    session_id = args.session_id or str(uuid.uuid4())

    launcher = args.launcher or workspace_launcher(workspace_root)
    if args.notify and launcher != "t3":
        fail(f"--notify works only with the t3 launcher (this spawn uses {launcher})")
    args.name = args.name or task_row.get("worker_name") or f"{task_row['title']} ({args.task})"
    if launcher == "t3":
        _main_t3(args, harness=harness, model=model, effort=effort, cwd=cwd,
                 seed_prompt=seed_prompt)
        return

    if args.ssh:
        # Remote worker: cwd is a REMOTE path — validate remotely, build ssh+tmux.
        if harness != "claude":
            fail(f"remote workers support only the claude harness for now "
                 f"(got {harness!r}) — opencode/codex pre-allocation would "
                 f"need their server APIs run on the remote host")
        cwd = args.cwd
        if not args.dry_run:
            _ssh_run(args.ssh, f'test -d {shlex.quote(cwd)}',
                     what=f"remote cwd check: {cwd}")
        mode, command = build_remote_claude_command(
            ssh_target=args.ssh, session_id=session_id, resume=args.resume,
            cwd=cwd, seed_prompt=seed_prompt, model=model,
            task=args.task, dry_run=args.dry_run,
        )
        session_tracked = True
        needs_submit = False  # remote is claude-only; claude auto-submits
    else:
        if not args.dry_run and shutil.which(harness) is None:
            fail(f"harness {harness!r} is not installed (not on PATH)")
        mode, command, session_id, session_tracked, needs_submit = build_command(
            harness=harness, session_id=session_id, resume=args.resume,
            cwd=cwd, seed_prompt=seed_prompt, model=model,
            title=args.name or args.task, dry_run=args.dry_run,
            effort=effort,
        )
    # The seed rides in the launch command as the harness's prompt argument
    # (auto-submitted) on BOTH a fresh spawn and a resume-with-follow-up — the only
    # difference is meaning (fresh = the task seed; resume = a follow-up ask). A
    # resume with no seed carries no prompt. `seed_in_command` tracks whether
    # `command` actually contains a prompt, so spawn() reports the right seed status.
    # For a typed-seed harness (opencode) the seed is NOT in the launch command —
    # spawn() types it into the TUI — so it must not be reported as such.
    seed_in_command = bool(seed_prompt) and not needs_submit

    name = args.name or task_row.get("worker_name") or f"{task_row['title']} ({args.task})"
    title = tab_title(name=name, task=args.task, harness=harness, model=model) if launcher == "iterm2" else name

    result = {
        "worker_name": name,
        "harness": harness,
        "model": model,
        "tab_title": title,
        # The EFFECTIVE session id — for opencode a fresh spawn mints it here, so
        # the dispatch skill must record THIS value, not an id it generated.
        # None for untracked harnesses (no `pwc set-session` for those).
        "session_id": session_id if session_tracked else None,
        "session_tracked": session_tracked,
        "cwd": cwd,
        "mode": mode,
        "command": command,
    }
    if effort:
        result["effort"] = effort
    decision = getattr(args, "_route_decision", None)
    if decision:
        result["routed"] = {"why": decision["why"], "quota": decision.get("quota")}
        if decision.get("effort"):
            result["routed"]["effort"] = decision["effort"]
    if args.ssh:
        result["runhost"] = args.runhost or args.ssh
        result["ssh"] = args.ssh
        result["tmux_session"] = _tmux_name(args.task)
        # How to reopen the viewport if the tab is closed (worker keeps running).
        result["attach_command"] = (
            f"ssh -t {shlex.quote(args.ssh)} tmux attach -t {_tmux_name(args.task)}")
    elif harness == "claude":
        result["transcript_expected"] = str(transcript_path(cwd, session_id))
    elif harness == "grok" and not grok_trusts(cwd):
        result["warning"] = (
            f"grok does not trust {cwd} yet, so it will NOT load AGENTS.md, project "
            f"instructions or skills. Answer its trust question in the new tab.")
        print(f"pwc: WARNING — {result['warning']}", file=sys.stderr)
    elif harness == "cursor-agent" and not cursor_trusts(cwd):
        result["warning"] = (
            f"cursor-agent does not trust {cwd} yet, so it will wait at its trust "
            f"question and send the seed only after it. Answer it in the new tab.")
        print(f"pwc: WARNING — {result['warning']}", file=sys.stderr)

    if launcher == "orca":
        if args.ssh:
            fail("--ssh and the orca launcher do not combine yet. A worker on "
                 "another Mac goes through a paired Orca server instead "
                 "(not built yet). Use --launcher iterm2 for --ssh.")
        if needs_submit:
            fail(f"the {harness} harness needs its seed typed into its TUI, and "
                 f"the orca launcher cannot do that yet. Use --launcher iterm2.")
    result["launcher"] = launcher

    if args.dry_run:
        result["dry_run"] = True
        if launcher == "orca":
            result["orca_workspace"] = orca_workspace_for(cwd)
        emit(result)
        return

    if launcher == "orca":
        result.update(spawn_orca(cwd=cwd, command=command,
                                 seed_in_command=seed_in_command, title=title))
        emit(result)
        return

    placement = spawn(cwd=cwd, command=command, seed_in_command=seed_in_command,
                      title=title, needs_submit=needs_submit,
                      typed_seed=seed_prompt if needs_submit else None,
                      workspace_root=workspace_root)
    result.update(placement)
    emit(result)


def _main_t3(args, *, harness, model, effort, cwd, seed_prompt):
    """The t3 launcher half of main(): no launch command, a T3 thread instead."""
    if args.ssh:
        fail("--ssh and the t3 launcher do not combine. T3 reaches other Macs "
             "through its own linked environments (not built in PWC yet). "
             "Use --launcher iterm2 for --ssh.")
    resume_thread = None
    if args.resume:
        sid = args.session_id or ""
        if sid.startswith(T3_PREFIX):
            resume_thread = sid[len(T3_PREFIX):]
        else:
            resume_thread = t3_imported_thread(harness, sid)
            if resume_thread is None:
                fail(f"the task's session {sid!r} is not a T3 thread, and T3 has not "
                     f"imported it. Import it on T3's Welcome page, or resume it with "
                     f"--launcher iterm2 or orca.")
    title = args.name or args.task
    result = {
        "worker_name": title,
        "harness": harness,
        "model": model,
        "tab_title": title,
        "cwd": cwd,
        "launcher": "t3",
        "session_tracked": True,
    }
    plan = t3_effort_plan(harness, effort, resume=bool(resume_thread))
    if effort and not (model and T3_PROVIDERS.get(harness)) and not resume_thread:
        # `--option` needs --provider and --model; a launch without a model has neither.
        plan = {"args": [], "effort_not_applied": effort,
                "effort_not_applied_reason": "the launch names no model, so T3 takes no option"}
    effort_args = plan.pop("args")
    result.update(plan)
    decision = getattr(args, "_route_decision", None)
    if decision:
        result["routed"] = {"why": decision["why"], "quota": decision.get("quota")}
    if args.dry_run:
        result.update(dry_run=True, t3_provider=T3_PROVIDERS.get(harness),
                      t3_model=t3_model(harness, model),
                      session_id=T3_PREFIX + resume_thread if resume_thread else None)
        emit(result)
        return
    result.update(spawn_t3(cwd=cwd, harness=harness, model=model,
                           seed_prompt=seed_prompt, title=title,
                           resume_thread=resume_thread, effort_args=effort_args))
    if getattr(args, "notify", False):
        result.update(register_t3_notify(result["t3_thread"], args.task))
    emit(result)


if __name__ == "__main__":
    main(sys.argv[1:])
