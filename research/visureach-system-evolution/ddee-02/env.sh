_ddee2="$PWD"
cd ../ddee-01
source env.sh
cd "$_ddee2"
export PYTHONPATH="$PWD:$PYTHONPATH"
unset _ddee2
