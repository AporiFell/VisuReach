# Source from shared-01 in an isolated research worker.
pushd ../ddee-02 >/dev/null
source env.sh
popd >/dev/null
export PYTHONPATH="$PYTHONPATH:$PWD/../ner-02:$PWD/../uro-08:$PWD/../aks-l-qcsf:$PWD"
export PYTHONHASHSEED=0
