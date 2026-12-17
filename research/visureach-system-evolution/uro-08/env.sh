# Source from uro-08 after setting Q5_EW and TMPDIR.
pushd ../uro-07 >/dev/null
source env.sh
popd >/dev/null
export PYTHONPATH="$PWD:$PYTHONPATH"
