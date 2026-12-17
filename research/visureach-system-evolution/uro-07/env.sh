# Source from uro-07. Always use a private, disk-backed TMPDIR.
export URO5_RESEARCH="$(cd .. && pwd)" URO6_HOME="$(cd ../uro-06 && pwd)"
export PYTHONPATH="$PWD:$URO5_RESEARCH/uro-04/relations:$URO5_RESEARCH/long-video/full:$URO5_RESEARCH/uro-05/agent:$URO5_RESEARCH/uro-05/diagnostics:$URO6_HOME/run:$URO6_HOME/a"
export URO4_SPILL_ROOT="${TMPDIR:?set private TMPDIR}" Q5_EW="${Q5_EW:?set clean EW root}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 URO5_NATIVE_CALL_TIMERS=0
