"""Linux process-tree CPU and largest reaped process RSS for source regression."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

METHOD = ("Linux wait4 for complete test process, including reaped children CPU; "
          "ru_maxrss is largest process, not simultaneous tree RSS. Fresh program and "
          "app-cache runs; OS page cache not reset. Includes synthetic generation, "
          "authorizations, three independent original verifications and subprocess close, "
          "not a product workload benchmark.")


def profile(repeats):
    script = Path(__file__).with_name("source_regression.py")
    expected = None
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        with tempfile.TemporaryFile() as out:
            proc = subprocess.Popen([sys.executable, str(script)], stdout=out)
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
            if proc.returncode:
                raise subprocess.CalledProcessError(proc.returncode, proc.args)
            out.seek(0)
            receipt = json.load(out)
        if expected is not None and receipt != expected:
            raise ValueError("independent source receipts changed within repeated run")
        expected = receipt
        samples.append(dict(wall_s=time.perf_counter() - start,
                            cpu_s=usage.ru_utime + usage.ru_stime,
                            largest_reaped_process_rss_kib=usage.ru_maxrss))
    return dict(method=METHOD, samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(json.dumps(profile(args.repeats), indent=2))
