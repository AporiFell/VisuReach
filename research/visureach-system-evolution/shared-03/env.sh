_s3="$PWD"
cd ../shared-02
source env.sh
cd "$_s3"
export PYTHONPATH="$PWD:$PYTHONPATH"
unset _s3
