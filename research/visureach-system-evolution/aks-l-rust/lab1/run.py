"""Gate-pinned synthetic circuit-0 trials. Run only AFTER an independent LAB-0 PASS."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import zlib

from verify import readback, digest

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent/'lab0'
sys.path.insert(0, str(AUDIT))
from scoring import check_scan, score, score_verified, require, ROLES, BUDGET

SIX = ['basic', 'objects', 'hypotheses', 'multiscale', 'joint', 'combined']
ALL = SIX + ['minus_objects', 'minus_hypotheses', 'minus_multiscale', 'minus_joint', 'extent']


def ns():
    return time.perf_counter_ns(), time.process_time_ns()


def elapsed(start):
    return [a-b for a, b in zip(ns(), start)]


def identity(path, obs, raw):
    meta = {k: obs[k] for k in ('shape', 'encoding', 'time_base', 'pts')}
    h = hashlib.sha256(json.dumps(meta, sort_keys=True, separators=(',', ':')).encode()+b'\n')
    h.update(raw)
    require(h.hexdigest() == obs['source_sha256'] == path.stem, 'source')
    require(obs['shape'] == [48, 112, 176, 3] and len(raw) == 48*112*176*3 and
            obs['encoding'] == 'RGB24', 'shape')
    require(len(obs['pts']) == 48 and all(type(p) is int for p in obs['pts'])
            and all(a < b for a, b in zip(obs['pts'], obs['pts'][1:])), 'PTS')
    require(obs['query']['budget'] == BUDGET and tuple(obs['query']['slots']) == ROLES,
            'query')


def trial(job, scratch):
    group, path, arm = job
    start = ns()
    header = path.read_bytes()
    obs = json.loads(header)
    packed = path.with_suffix('.rgb.z').read_bytes()
    decode = ns()
    raw = zlib.decompress(packed)
    costs = {'decode': elapsed(decode)}
    identity(path, obs, raw)
    call = time.perf_counter_ns()
    result = json.loads(subprocess.check_output(
        [sys.executable, '-ISB', 'locator.py', arm], cwd=scratch,
        input=header.strip()+b'\n'+raw, timeout=10, env={}))
    costs['spawn_and_call_ns'] = time.perf_counter_ns()-call
    costs['locate'] = [result.pop('wall_ns'), result.pop('cpu_ns')]
    costs['worker_peak_kib'] = result.pop('peak_kib')
    costs["worker_cpu_ns"] = result.pop("worker_cpu_ns")
    costs['packed_bytes'] = len(packed)
    check_scan(48, result['reads'])
    require(result['query_sha256'] == digest(obs['query']) and
            result['source_sha256'] == path.stem and result['time_base'] == obs['time_base']
            and result['stream'] == 'single-rgb24' and result['proposal_only'] is True,
            'binding')
    costs['request_wall_ns'] = time.perf_counter_ns()-start[0]
    return dict(group=group, source=path.stem, arm=arm, costs=costs, result=result)


def evaluate(record, root):
    folder = root if record['group'] == 'primary' else root/record['group']
    path = folder/'input'/(record['source']+'.json')
    obs = json.loads(path.read_bytes())
    result = record['result']
    proposals = [dict(slot=c['slot'], native_xywh=c['native_xywh'], pts=c['pts'],
                      source_sha256=result['source_sha256'], time_base=result['time_base'])
                 for c in result['candidates']]
    oracle = json.loads((folder/'oracle'/path.name).read_bytes())['oracle']
    before = score(obs, oracle, proposals, result['remaining'])
    start = ns()
    post, pixels = readback(path, obs, result)
    record['costs']['readback'] = elapsed(start)
    after = score_verified(obs, oracle, proposals, post)
    record.update(before=before, post=post, readback_pixels=pixels,
                  post_false_exclusion=after['false_exclusion'],
                  post_exact=set(post) == set(oracle['visible_hypotheses']))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixtures', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    require(hashlib.sha256((AUDIT/"audit.json").read_bytes()).hexdigest() ==
            "abef665197805222db897595acacdeb65c2572751efb8c2ba4603e6ab1d5fa47", "audit digest")
    require(hashlib.sha256((AUDIT/"scoring.py").read_bytes()).hexdigest() ==
            "2a1da106c2c1d832d467345b75ddcdf50f958f744f450c6edb935a3e87ae0a0a", "scoring digest")
    gate = json.loads((AUDIT/'audit.json').read_bytes())
    require(gate['gate'] == 'PASS: synthetic fixed-query localization only', 'LAB-0 gate')
    root = args.fixtures.resolve()
    links = json.loads((root/'links.json').read_bytes())
    require(gate['pair_index_sha256'] == digest(links) and len(links) == 112, 'audit pins')
    require(digest(json.loads((root/"mirror_links.json").read_bytes())) == gate["mirror_index_sha256"], "mirror pins")
    args.out.mkdir(mode=0o700)
    raw_path = args.out/'raw.jsonl'
    with TemporaryDirectory() as scratch, raw_path.open('x') as out:
        shutil.copyfile(HERE/'locator.py', Path(scratch)/'locator.py')
        for group in ['primary', 'paired', 'boundary', 'mirror']:
            folder = root if group == 'primary' else root/group
            paths = sorted((folder/'input').glob('*.json'))
            if group == 'mirror':
                keys = set(json.loads((root/'mirror_links.json').read_bytes()).values())
            else:
                keys = set(links) if group == 'primary' else {v[group] for v in links.values()}
            require({p.stem for p in paths} == keys and len(paths) == 112, group)
            arms = ALL if group == 'primary' else SIX
            jobs = [(group, p, a) for i, p in enumerate(paths)
                    for a in arms[i % len(arms):] + arms[:i % len(arms)]]
            # Serial primary measurements; diagnostic clocks/sequences are correctness only.
            print(group, len(jobs), flush=True)
            with ThreadPoolExecutor(max_workers=1 if group == 'primary' else 3) as pool:
                for record in pool.map(lambda j: trial(j, scratch), jobs):
                    out.write(json.dumps(record, separators=(',', ':'))+'\n')
            out.flush()
    # No labels opened by this program until ALL proposals are frozen.
    with raw_path.open() as data, (args.out/'scored.jsonl').open('x') as out:
        for row in data:
            out.write(json.dumps(evaluate(json.loads(row), root), separators=(',', ':'))+'\n')


if __name__ == '__main__':
    main()
