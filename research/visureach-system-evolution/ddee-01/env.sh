# Source in this folder from a clean isolated checkout atop Demand Relationships.
# Q5_EW and private writable TMPDIR must already be set.
_ddee="$PWD"
cd ../demand-relationships
source env.sh
cd "$_ddee"
export PYTHONPATH="$PWD:$PYTHONPATH"
unset _ddee
