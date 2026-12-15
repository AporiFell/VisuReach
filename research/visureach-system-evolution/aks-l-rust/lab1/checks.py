"""Post-run controls, no fresh locator invocation. Abort on any regression."""
from copy import deepcopy
import json
from pathlib import Path
import sys

from run import score, check_scan, ROLES, ALL, SIX
from verify import readback


def rejected(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('invalid control accepted')


def checks(root, results):
    if not __debug__:
        raise ValueError('enable assertions')
    with results.open() as f:
        data = [json.loads(line) for line in f]
    by_key = {(r['source'], r['arm']): r for r in data}
    assert len(by_key) == len(data) == 112*(len(ALL)+3*len(SIX))
    for r in data:
        res = r['result']
        assert res['proposal_only'] is True and not r['before']['false_exclusion']
        assert not r['post_false_exclusion'] and set(res) == {
            'proposal_only', 'source_sha256', 'time_base', 'stream', 'query_sha256',
            'candidates', 'remaining', 'reads', 'pending'}
        check_scan(48, res['reads'])
        for c in res['candidates']:
            assert set(c) in ({'slot', 'pts', 'native_xywh', 'cue', 'tested'},
                              {'slot', 'pts', 'native_xywh', 'cue', 'tested', 'tests', 'pairs'})
        assert res['pending'] == [s for s in ROLES if not any(c['slot'] == s for c in res['candidates'])]
    for s in sorted(set(r['source'] for r in data)):
        assert by_key[s, 'basic']['result']['candidates'] == by_key[s, 'joint']['result']['candidates']
    controls = 0
    for path in sorted((root/'input').glob('*.json')):
        s = path.stem
        res = by_key[s, 'combined']['result']
        assert res['candidates'] == by_key[s, 'minus_joint']['result']['candidates']
        obs = json.loads(path.read_bytes())
        truth = json.loads((root/'oracle'/path.name).read_bytes())['oracle']
        all_open = ['port_0', 'port_1', 'external']
        assert readback(path, obs, res)[0] == truth['visible_hypotheses']
        route = [c for c in res['candidates'] if c['slot'] == 'route']
        for proposals in ([], route*2, [dict(route[0], native_xywh=[0, 0, 6, 6])]):
            assert readback(path, obs, dict(res, candidates=proposals))[0] == all_open
        for bad in [dict(source_sha256='x'), dict(time_base=[1, 1]), dict(stream='other'),
                    dict(query_sha256='x'), dict(proposal_only=False)]:
            rejected(readback, path, obs, dict(res, **bad))
        # Alter locator's route cue. Independent verifier must ignore it.
        fake = deepcopy(res)
        for c in fake['candidates']:
            c['cue'] = '#000000'
        assert readback(path, obs, fake)[0] == truth['visible_hypotheses']
        rejected(score, obs, truth, [], ['external'])
        controls += 10
    print(len(data), 'scored trials;', controls, 'mutation/abstention controls')


if __name__ == '__main__':
    checks(Path(sys.argv[1]), Path(sys.argv[2]))
