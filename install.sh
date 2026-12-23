#!/bin/zsh
# Install PWC skills and the workspace database.
# Usage: ./install.sh <workspace-dir> [pwc|short]
# The naming choice defaults to pwc and persists across reinstalls.
# Reinstall after updating this repository to refresh the skill copies.

set -euo pipefail

PWC_SRC="$(cd "$(dirname "$0")" && pwd)"
WS="${1:-$PWD}"
PREFIX="${2:-}"
if [[ ! -d "$WS" ]]; then
  echo "pwc: workspace does not exist: $WS" >&2
  exit 1
fi
if [[ -n "$PREFIX" ]]; then
  CHOICE="$(python3 "$PWC_SRC/scripts/install_skills.py" --prefix "$PREFIX")"
else
  CHOICE="$(python3 "$PWC_SRC/scripts/install_skills.py")"
fi

# A clone of PWC itself: block a push that holds personal details.
if git -C "$PWC_SRC" rev-parse --git-dir >/dev/null 2>&1; then
  git -C "$PWC_SRC" config core.hooksPath .githooks
fi

# 1b. The pwc CLI — one named command for the whole deterministic mechanism, on
#     PATH so the coordinator AND any worker (whatever harness, whatever cwd) can
#     run `pwc ...` instead of an opaque python3 path.
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
ln -sfn "$PWC_SRC/bin/pwc" "$BIN_DIR/pwc"
echo "linked pwc -> $BIN_DIR/pwc"
# The T3 webhook watcher: standalone, stdlib-only. See docs/t3-notify.md.
ln -sfn "$PWC_SRC/scripts/t3_notify.py" "$BIN_DIR/t3-notify"
echo "linked t3-notify -> $BIN_DIR/t3-notify"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "pwc: warning: $BIN_DIR is not on your PATH — add it to use \`pwc\`" >&2 ;;
esac

# 2. Per-workspace task database.
mkdir -p "$WS/.pwc"
python3 "$PWC_SRC/scripts/taskdb.py" --workspace "$WS" init

# 3. Splice the PWC section into the workspace CLAUDE.md so every session there
#    knows PWC is set up (and the coordinator opens with /pwc-show-work). Idempotent;
#    leaves any existing CLAUDE.md content untouched.
python3 "$PWC_SRC/scripts/claude_md.py" --target "$WS/CLAUDE.md" --prefix "$CHOICE"

echo "pwc: installed"
echo "     skills:          $CHOICE names in ~/.agents/skills, ~/.claude/skills and ~/.cursor/skills"
echo "     cli:              $BIN_DIR/pwc"
echo "     task database:    $WS/.pwc/taskdb.db"
echo "     CLAUDE.md:        PWC section added to $WS/CLAUDE.md"
echo "     run $([[ "$CHOICE" == pwc ]] && echo /pwc-show-work || echo /show-work) in $WS"
