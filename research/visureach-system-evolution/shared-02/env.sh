_s2="$PWD"
cd ../shared-01
source env.sh
cd "$_s2"
export PYTHONPATH="$PWD:$PWD/../uro-03:$PYTHONPATH"
unset _s2
