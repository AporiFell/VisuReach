"""Child-reentering research-only driver, same supervisor and wall boundary."""
from hashlib import sha256
from pathlib import Path
import os

source8 = Path(__file__).resolve().parent.parent/'uro-07/worker.py'
raw8 = source8.read_bytes()
if sha256(raw8).hexdigest() != '31e84e8a6d9824e007a61dcf9cfcfcf1fd2d1feb651200a2577bcd917d5503be':
    raise ValueError('unexpected worker')
if os.environ.get('PACKET8') == '1':
    import packet8
    import windows
    windows.ordered = packet8.compact
exec(compile(raw8, str(source8), 'exec'),globals())
