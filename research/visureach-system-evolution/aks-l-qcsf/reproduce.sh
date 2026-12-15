#!/bin/sh
# From a clean checkout, with the study venv active. No downloads or model APIs.
set -eu
if [ "$#" != 4 ]; then echo 'usage: sh reproduce.sh AKS_DIR MODEL_DIR APOLLO_M4V NEW_SCRATCH' >&2; exit 2; fi
Q=$(realpath "$(dirname "$0")")
A=$(realpath "$1"); M=$(realpath "$2"); V=$(realpath "$3")
mkdir "$4"; W=$(realpath "$4")
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
python "$Q/test_contract.py"
python "$Q/fixture.py" "$A" "$M" "$W/photo"
(cd "$Q" && python - "$A" <<'PY'
import json, sys
from selector import replay
print(json.dumps([replay(sys.argv[1], d) for d in range(1, 7)], indent=2))
PY
) > "$W/depth.json"
for name in shared serial mixed dense serial-2 shared-2; do
  python "$Q/trial.py" "$A" "$M" "$W/photo" "${name%-2}" "$W/photo/$name"
done
python "$Q/host.py" "$W/photo"
python "$Q/apollo.py" "$A" "$M" "$V" "$W/apollo"
python "$Q/report.py" "$W/photo" "$W/apollo" "$W/depth.json" > "$W/results.json"
echo "$W/results.json"
