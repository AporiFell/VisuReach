"""Linux parent-side process meter. No private process metadata in published results."""
from collections import Counter
import json
import os
from resource import getrusage, RUSAGE_CHILDREN
import subprocess
import sys
import tempfile
from time import perf_counter_ns, process_time_ns, sleep

from inputs_q5 import ensure


def wire(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()


def child_cpu():
    r = getrusage(RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def env():
    return dict(os.environ, PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
                TRANSFORMERS_OFFLINE="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="2",
                OMP_NUM_THREADS="2", TOKENIZERS_PARALLELISM="false")


def launch(entry, packet, timeout_s=300):
    """One isolated process per complete request. Caller must not reap unrelated processes."""
    import psutil
    raw = wire(packet)
    peak = samples = max_gap = 0
    seen = {}
    with tempfile.TemporaryFile() as incoming, tempfile.TemporaryFile() as outgoing:
        incoming.write(raw)
        incoming.seek(0)
        cpu_start, sampler_start = child_cpu(), process_time_ns()
        start = prior = perf_counter_ns()
        with subprocess.Popen([sys.executable, "-B", str(entry)], stdin=incoming,
                              stdout=outgoing, env=env()) as child:
            owner = psutil.Process(child.pid)
            while child.poll() is None:
                now = perf_counter_ns()
                if now - start > timeout_s * 10**9:
                    for descendant in owner.children(recursive=True):
                        try:
                            descendant.kill()
                        except psutil.NoSuchProcess:
                            pass
                    child.kill()
                    raise TimeoutError("request timed out")
                rss = 0
                try:
                    tree = [owner] + owner.children(recursive=True)
                except psutil.NoSuchProcess:
                    break
                for proc in tree:
                    try:
                        rss += proc.memory_info().rss
                        seen[proc.pid, proc.create_time()] = proc.name()
                    except (psutil.NoSuchProcess, psutil.ZombieProcess):
                        continue
                peak = max(peak, rss)
                samples += 1
                max_gap = max(max_gap, now - prior)
                prior = now
                sleep(0.004)
            code = child.wait()
        end = perf_counter_ns()
        cpu = child_cpu() - cpu_start
        monitor_cpu = process_time_ns() - sampler_start
        ensure(code == 0, f"worker failed: {code}")
        outgoing.seek(0)
        payload = outgoing.read()
    reply = json.loads(payload)
    reply["cost"] = dict(wall_ns=end - start, cpu_ns=round(cpu * 1e9),
                         tree_rss_peak_bytes=peak, rss_samples=samples,
                         sample_max_gap_ns=max(max_gap, end - prior),
                         monitor_cpu_ns=monitor_cpu,
                         observed_processes=dict(Counter(seen.values())),
                         packet_bytes=len(raw), response_bytes=len(payload))
    return reply
