#!/usr/bin/env bash
# Run from this checkout with clean dependency checkouts and authorized local media.
set -eo pipefail
umask 077
: "${MEDIA:?Directory containing the four authorized sources}"
: "${Q5_EW:?Clean pinned EvidenWeft worktree}"
: "${Q5_PL:?Clean pinned PrediLoom worktree}"
: "${P:?A new private output directory outside the repository}"
for path in "$MEDIA" "$Q5_EW" "$Q5_PL" "$P"; do [[ "$path" = /* ]]; done
cd "$(dirname "$0")"
here=$PWD
root=$(git rev-parse --show-toplevel)
base=78c402cb3aa24ed50a52065d89efbbeb21331202
[[ "$P" != "$root"/* && "$P" != *:* && "$P" != *%* ]]
mkdir "$P"
mkdir "$P/tmp"
export Q5_EW Q5_PL TMPDIR="$P/tmp" SHARED_PYTHON="$(command -v python)"
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset PYTHONOPTIMIZE
# Do not inherit paths into research worktrees in the deployed product.
export PYTHONPATH="${SHARED_SITE_PACKAGES:-}"
archive=$(cd "$root" && npm pack --ignore-scripts --silent --pack-destination "$P")
tar -xzf "$P/$archive" -C "$P"
export SHARED_PLUGIN="$P/package/video_observer_offline060"
python -B - "$P/package" <<'PY'
from checkpoint04 import check_package
from pathlib import Path
import sys
check_package(Path(sys.argv[1]))
PY
# The oracle runs in a different process and worktree. Nothing from it enters the plugin.
git worktree add --detach "$P/base" "$base"
trap 'git -C "$root" worktree remove "$P/base"' EXIT
(
  cd "$P/base/research/visureach-system-evolution/shared-03"
  source env.sh
  export PYTHONPATH="${SHARED_SITE_PACKAGES:+$SHARED_SITE_PACKAGES:}$PYTHONPATH"
  python -B "$here/oracle.py" "$MEDIA/1sTQOxXFO44.mp4"
) > "$P/H04-oracle.json"
git worktree remove "$P/base"
trap - EXIT
cmp results/H04-oracle.json "$P/H04-oracle.json"
taskset -c "${CONTROL_CPU:-0}" python -B controls04.py > "$P/controls.jsonl"
taskset -c "${CONTROL_CPU:-0}" python -B scope04.py > "$P/scope.json"
taskset -c "${CONTROL_CPU:-0}" node lifecycle04.mjs > "$P/lifecycle.json"
taskset -c "${CONTROL_CPU:-0}" python -B fallback04.py > "$P/fallback.jsonl"
if [[ "${CHECKS_ONLY:-0}" == 1 ]]; then
  echo "Controls only. No natural task results produced."
  exit 0
fi
taskset -c "${JOINT_CPUS:-5-8}" python -B validate04.py "$MEDIA" > "$P/joint.jsonl"
python -B checkpoint04.py --replay "$P"
