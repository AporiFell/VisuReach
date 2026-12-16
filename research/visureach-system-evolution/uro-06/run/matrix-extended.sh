#!/usr/bin/env bash
set -euo pipefail
D=${URO6_OUT_ROOT:?}
export URO6_HOME=${URO6_HOME:-"$D/frozen"}
py=${PYTHON:?}
export URO5_NATIVE_CALL_TIMERS=0
# Extra crossover lanes to counter the first cohort's strong location dispersion.
for r in 3 4; do
 if ((r==3)); then arms=(A C joint B); else arms=(B joint C A); fi
 cpu=(1 2 3 7); monitors=(0 0 8 8)
 pids=()
 for i in 0 1 2 3; do
   a=${arms[$i]}
   d1=joint
   [[ $a != joint ]] || d1=off
   URO6_D1=$d1 taskset -c "${monitors[$i]}" "$py" -B "$URO6_HOME/run/profile06.py" \
       "$D/tmp/media/4ZK-m01XSQ8.mp4" "$D/run/298-r${r}-${a}.json" --mode "$a" --cpu "${cpu[$i]}" --seconds 600 &
   pids+=($!)
 done
 bad=0
 for id in "${pids[@]}"; do wait "$id" || bad=1; done
 (( bad == 0 )) || exit 1
done
