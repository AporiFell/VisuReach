# shellcheck shell=bash
# Source the exact pinned environment, then run one matrix at a time.
# Purposefully no launching other tasks or sourcing credentials.
set -eu
: "${Q5_EW:?use verified EvidenWeft checkout}"
: "${TMPDIR:?use a private temporary directory}"
: "${BASE_FIXTURES:?use individually generated and verified controls}"
: "${NAT:?use the authorized SHA-pinned original directory}"
phase="${1:-}"
: "${CORES:=1,2}"
source env.sh
case "$phase" in
  natural-short)
    taskset -c "$CORES" python -B experiment2.py matrix 298 "$NAT/4ZK-m01XSQ8.mp4" \
      --proof --lanes B,D-cold,D --queries 3 --repeat 2 --deadline 50 --out "$TMPDIR/298-short.jsonl"
    ;;
  synthetic-full)
    taskset -c "$CORES" python -B experiment2.py matrix u4 "$BASE_FIXTURES/control.mkv" \
      --proof --repeat 2 --deadline 35 --out "$TMPDIR/U4-full.jsonl"
    ;;
  one-shot)
    taskset -c "$CORES" python -B experiment2.py matrix u4 "$BASE_FIXTURES/control.mkv" \
      --proof --queries 1 --lanes A,B,C,D --repeat 2 --deadline 30 --out "$TMPDIR/U4-one.jsonl"
    ;;
  natural-e)
    taskset -c "$CORES" python -B experiment2.py matrix 298 "$NAT/4ZK-m01XSQ8.mp4" \
      --lanes B,C-raster,D --offset 7 --queries 2 --deadline 90 --out "$TMPDIR/298-e.jsonl"
    ;;
  dense)
    for mode in cfr vfr; do
      taskset -c "$CORES" python -B experiment2.py matrix "$mode" "$BASE_FIXTURES/$mode.mkv" \
        --lanes B,C,C-raster,C-features,D,E --deadline 40 --out "$TMPDIR/$mode-full.jsonl"
    done
    ;;
  *)
    printf '%s\n' 'Choose natural-short, synthetic-full, one-shot, natural-e or dense.' >&2; exit 2
    ;;
esac
