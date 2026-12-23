#!/usr/bin/env python3
"""Stop personal details from reaching this public repository.

Two kinds of rules:

  * built in: email addresses, home folder paths and access tokens;
  * private: one regular expression per line in ~/.config/pwc/leak-words.txt, or
    in the PWC_LEAK_WORDS variable (CI). Names of clients, people and machines
    go there. The list stays out of this repository, because it is the leak.

The output names the file, the line and the rule, never the matched text: CI
logs of a public repository are public.

Usage:
  leak_check.py             # every tracked file
  leak_check.py --pre-push  # the commits git is about to push (reads stdin)
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

# Made-up names that examples and tests may use in a home folder path.
PLACEHOLDERS = "me|you|user|g|buildbox|<[^>]+>"

BUILT_IN = {
    "email address": r"[\w.+-]+@(?!(?:example\.|users\.noreply|anthropic\.com|github\.com))"
                     r"[\w-]+\.[a-z]{2,}(?![\w.])",
    "home folder path": rf"/(?:Users|home)/(?!(?:{PLACEHOLDERS})(?![\w.-]))[\w.-]+",
    "access token": r"(?:ghp_|github_pat_|sk-|xox[bp]-|AKIA)[A-Za-z0-9_-]{16,}",
}
# The licence names its copyright holder on purpose.
SKIP_FILES = {"LICENSE"}


def private_rules() -> dict[str, str]:
    text = os.environ.get("PWC_LEAK_WORDS")
    if not text:
        base = os.environ.get("PWC_CONFIG_DIR") or str(Path.home() / ".config" / "pwc")
        path = Path(base) / "leak-words.txt"
        text = path.read_text() if path.exists() else ""
    words = [w.strip() for w in text.splitlines()]
    return {f"private word {i}": w for i, w in enumerate(words, 1)
            if w and not w.startswith("#")}


def scan(lines, rules: dict[str, str]) -> list[str]:
    """`lines` is an iterable of (where, text). Returns one finding per rule hit."""
    compiled = {name: re.compile(rx, re.I) for name, rx in rules.items()}
    return [f"{where}: {name}" for where, text in lines
            for name, rx in compiled.items() if rx.search(text)]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True,
                          text=True, errors="replace").stdout


def tracked_lines():
    for name in _git("ls-files", "-z").split("\0"):
        if not name or name in SKIP_FILES:
            continue
        yield f"{name} (file name)", name
        try:
            text = Path(name).read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            yield f"{name}:{n}", line


def pushed_lines(refs: str):
    """Added lines and messages of every commit that is new to the remote.

    The commit author is not scanned: it is the git identity the contributor
    chose to publish under, and it is on every commit.
    """
    for ref in refs.splitlines():
        _, local, _, remote = ref.split()
        if not local.strip("0"):  # branch deletion
            continue
        known = remote.strip("0") and subprocess.run(
            ["git", "cat-file", "-e", remote], capture_output=True).returncode == 0
        spec = [f"{remote}..{local}"] if known else [local, "--not", "--remotes"]
        for sha in _git("rev-list", *spec).split():
            short = sha[:8]
            for line in _git("show", "-s", "--format=%B", sha).splitlines():
                # Trailers carry addresses, so only private words apply to messages.
                yield f"commit {short} (message)", line
            path = ""
            for line in _git("show", "--format=", "--unified=0", sha).splitlines():
                if line.startswith("+++ "):
                    path = line[6:]
                elif line.startswith("+") and path not in SKIP_FILES:
                    yield f"commit {short} {path}", line[1:]


def main(argv: list[str]) -> int:
    private = private_rules()
    if "--pre-push" in argv:
        items = list(pushed_lines(sys.stdin.read()))
        messages = [i for i in items if i[0].endswith("(message)")]
        code = [i for i in items if not i[0].endswith("(message)")]
        found = scan(messages, private) + scan(code, {**BUILT_IN, **private})
    else:
        found = scan(tracked_lines(), {**BUILT_IN, **private})
    if not private:
        print("leak_check: no private word list; only the built-in rules ran",
              file=sys.stderr)
    for finding in dict.fromkeys(found):
        print(finding, file=sys.stderr)
    if found:
        print("leak_check: personal details found; nothing may be published",
              file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
