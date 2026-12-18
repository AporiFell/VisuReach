#!/usr/bin/env bash
# Run from shared-03. All generated private files go into a fresh directory.
set -eo pipefail
umask 077
: "${Q5_EW:?Absolute path to pinned EvidenWeft}"
: "${MEDIA:?Private directory with all five authorized media files}"
: "${P:?New absolute replay directory}"
[[ "$P" = /* && "$MEDIA" = /* && "$Q5_EW" = /* ]]
mkdir "$P"
mkdir "$P/tmp"
export TMPDIR="$P/tmp"
source env.sh
python -B checks03.py -v
python -B ../shared-01/checks.py -v
python -B ../shared-02/controls02.py
taskset -c 5-8 python -B certify03.py "$MEDIA" "$P" 381 298 H02 H03 644 > "$P/certify.jsonl"
taskset -c 5-8 python -B controls03.py "$MEDIA" "$P" CFR VFR openB offset other 298 381 H02 H03 644 > "$P/controls.jsonl"
taskset -c 5-8 python -B cold_test03.py "$MEDIA" "$P" > "$P/cold.json"
taskset -c 0 python -B audit03.py "$MEDIA" 298 > "$P/audit.jsonl"
taskset -c 0 python -B mcp_test03.py "$MEDIA" 381 > "$P/mcp.json"
taskset -c 0 python -B cache03.py "$MEDIA" 298 > "$P/cache298.jsonl"
python -B bench03.py "$MEDIA" 644 A,C,D,B,E,F,G > "$P/644.jsonl"
for pair in 381:A 298:C H02:A H03:C 381:D 298:B H02:D H03:B \
            381:B 298:D H02:B H03:D 381:C 298:A H02:C H03:A \
            381:G 298:E H02:F H03:G 381:F 298:F H02:E H03:E \
            381:E 298:G H02:G H03:F; do
  python -B bench03.py "$MEDIA" "${pair%:*}" "${pair#*:}" >> "$P/${pair%:*}.jsonl"
done
python -B summarize03.py "$P" > "$P/TABLES.md"
node checkpoint03.mjs "$P"
# Optional extended controls. Keep the first and repeated estimates distinct.
if [[ "${EXTRA:-0}" == 1 ]]; then
  taskset -c 0 python -B cache03.py "$MEDIA" 381 > "$P/cache381.jsonl"
  S03_SECONDARY=1 python -B bench03.py "$MEDIA" 644 B,A > "$P/644-ba.jsonl"
  python -B bench03.py "$MEDIA" 644 D,C > "$P/644-dc.jsonl"
  mkdir "$P/extended"
  cp "$P"/{298,381,H02,H03,certify}.jsonl "$P/extended/"
  cat "$P"/{644,644-ba,644-dc}.jsonl > "$P/extended/644.jsonl"
  python -B summarize03.py "$P/extended" > "$P/extended/TABLES.md"
fi
