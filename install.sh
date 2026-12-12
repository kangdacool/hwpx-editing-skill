#!/usr/bin/env bash
# Install the skills (hwpx-editing, hwp5-reading) into an AI agent's skills directory.
#
# Usage:
#   ./install.sh <agent> [<agent> ...]   copy the skill into each agent's dir
#   ./install.sh all                      install into every known agent
#   ./install.sh --link <agent>           symlink instead of copy (stays in sync)
#
# Agents: claude  codex  cursor  gemini  openclaw
set -euo pipefail

SKILLS=(hwpx-editing hwp5-reading)
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO_DIR/skills/hwpx-editing"

LINK=0
AGENTS=()
for arg in "$@"; do
  case "$arg" in
    --link) LINK=1 ;;
    all) AGENTS=(claude codex cursor gemini openclaw) ;;
    claude|codex|cursor|gemini|openclaw) AGENTS+=("$arg") ;;
    -h|--help|"")
      grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown agent: $arg (try: claude codex cursor gemini openclaw all)"; exit 1 ;;
  esac
done

if [ ${#AGENTS[@]} -eq 0 ]; then
  echo "Nothing to do. Example:  ./install.sh claude"; exit 1
fi

if [ ! -f "$SRC/SKILL.md" ]; then
  echo "ERROR: $SRC/SKILL.md not found — run this from the repo root."; exit 1
fi

dest_dir_for() {
  case "$1" in
    claude)   echo "$HOME/.claude/skills" ;;
    codex)    echo "$HOME/.codex/skills" ;;
    cursor)   echo "$PWD/.cursor/skills" ;;       # project-scoped
    gemini)   echo "$HOME/.gemini/skills" ;;
    openclaw) echo "$HOME/.openclaw/skills" ;;
  esac
}

for agent in "${AGENTS[@]}"; do
  base="$(dest_dir_for "$agent")"
  mkdir -p "$base"
  for SKILL_NAME in "${SKILLS[@]}"; do
    src="$REPO_DIR/skills/$SKILL_NAME"
    dest="$base/$SKILL_NAME"
    rm -rf "$dest"
    if [ "$LINK" -eq 1 ]; then
      ln -s "$src" "$dest"
      echo "linked  $agent  →  $dest  ->  $src"
    else
      cp -r "$src" "$dest"
      echo "copied  $agent  →  $dest"
    fi
  done
done

echo
echo "Done. Restart your agent (or start a new session)."
echo "Claude Code: type /skills and look for 'hwpx-editing' and 'hwp5-reading'."
echo "Python deps: pip install lxml olefile pillow"
echo "Sanity check: python \"$SRC/scripts/selftest.py\""
