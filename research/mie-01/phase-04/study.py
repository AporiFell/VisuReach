"""No network, external media, ASR, OCR or product entry points."""
from copy import deepcopy
import json
from tempfile import TemporaryDirectory

from planner import (TRACE, digest, encode, evidence, fixture, plan, relation,
                     subtitle_result)
from store import Store


def scenario(objects, manifest, trace, selective, shared):
    with TemporaryDirectory() as tmp:
        store = Store(tmp, objects, manifest, shared)
        claims = []
        for batch, requests in enumerate(trace):
            queued = []
            for n, (session, intent, lang) in enumerate(requests):
                rid = f'{batch}.{n}'
                p = plan(intent, lang, manifest)
                fetch = p['fetch'] if selective else ['full']
                tickets = {key:store.subscribe(session, rid, key) for key in fetch}
                queued.append((rid, intent, lang, p, tickets))
            store.drain()
            for rid, intent, lang, p, tickets in queued:
                for k in p['requested']:
                    t = tickets[k if selective else 'full']
                    observed = evidence(store.read(t), manifest, k, whole=not selective)
                    claims.append(dict(request=rid, intent=intent, language=lang, ticket=t['id'],
                                       observation=observed))
        rec = store.receipt()
        rec['claims'] = claims
        return rec


def matrix(manifest):
    missing = deepcopy(manifest)
    missing['tracks'] = {k:v for k,v in missing['tracks'].items() if v['kind'] != 'subtitle'}
    rows = {}

    def check(label, expected, result):
        assert result['state'] == expected
        if expected not in ('selected','approved_full'):
            assert result['fetch'] == []
        rows[label] = result

    check('unknown', 'capability_unknown', plan('summary', 'en', manifest, 'unknown'))
    check('unsupported', 'unsupported', plan('joint', 'zh', manifest, 'container_only'))
    check('opt_in_full', 'approved_full', plan('joint', 'zh', manifest, 'container_only', True))
    check('no_track', 'missing_track', plan('subtitles', 'zh', missing))
    check('wrong_language', 'language_mismatch', plan('subtitles', 'vi', manifest))
    check('probe_failed', 'failed', plan('event', 'zh', manifest, probe='failed'))
    check('not_checked', 'not_checked', plan('dialogue', 'zh', manifest, probe='not_checked'))
    check('explicit', 'selected', plan('summary', 'zh', manifest, explicit={'audio':1}))
    check('bad_selection', 'invalid_selection', plan('summary', 'zh', manifest, explicit={'audio':0}))
    check('speech_instead', 'selected', plan('dialogue', 'zh', manifest, channels=['audio']))
    check('both', 'selected', plan('dialogue', 'zh', manifest, channels=['subtitle','audio']))
    assert rows['explicit']['fetch'] == ['1'] and rows['both']['fetch'] == ['3','2']
    states = [subtitle_result(*a) for a in [([], 'ok', False), ([], 'ok', True, True),
              ([], 'ok'), ([' '], 'ok'), (['draft'], 'ok'), (['OK'], 'ok')]]
    assert states == ['not_checked','failed','checked_empty','blank','no_match','hit']
    return dict(plans=rows, synthetic_cue_states=states)


def verify_clock(objects, manifest):
    refs = {}
    # An independent, hand-specified set of exact starts and stops in seconds.
    spans = [('5','9'),('45/8','69/8'),('29/5','44/5'),('43/8','65/8'),('11/2','77/10')]
    for i, (a,b) in enumerate(spans):
        key = str(i)
        full = evidence(objects['full'], manifest, key, True)
        projection = evidence(objects[key], manifest, key)
        assert projection == full and projection['span'] == [a,b]
        assert projection['anchor']['stream'] == i
        refs[key] = full
    v,a,s = refs['0'],refs['2'],refs['3']
    checks = dict(overlap=relation(v,a), competition=relation(v,s,True),
                  unknown_clock=relation(v,dict(a,mapping='unknown')),
                  different_source=relation(v,dict(a,parent=digest(b'other synthetic source'))),
                  touching=relation(v,dict(s,span=['9','10'])))
    assert list(checks.values()) == ['time_overlap_only','conflict','unresolved','unresolved','no_overlap']
    return dict(projections=refs, controlled_relation_states=checks)


def compare(objects, manifest, trace):
    result = {}
    for mode, shared, selective in [('whole',False,False),('whole_shared',True,False),
                                    ('select',False,True),('select_shared',True,True)]:
        rec = scenario(objects, manifest, trace, selective, shared)
        actual = [{k:v for k,v in r.items() if k != 'ticket'} for r in rec['claims']]
        if mode == 'whole':
            expected = actual
        assert actual == expected
        rec['proof_set_sha256'] = digest(encode(actual))
        result[mode] = rec
    return result


def main():
    objects, manifest = fixture()
    main_trace = compare(objects,manifest,TRACE)
    base = main_trace['whole']['stats']
    plan_result = main_trace['select_shared']['stats']
    assert all(plan_result[k] < base[k] for k in ('bytes','started'))
    assert [c['observation']['anchor']['stream'] for c in main_trace['whole']['claims']] == [3,2,0,0,2,3,0,3,3,1]
    joint_only = compare(objects,manifest,[[('A','joint','zh')]])
    assert joint_only['whole_shared']['stats']['started'] < joint_only['select_shared']['stats']['started']
    return dict(schema='mie.acquisition.synthetic.v1', manifest=manifest,
                catalog_bytes=len(encode(manifest)), trace=TRACE, capability_checks=matrix(manifest),
                clock_checks=verify_clock(objects,manifest), baseline_and_arms=main_trace,
                single_joint=joint_only, model_inference=False, network=False)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(main(),sort_keys=True,indent=2))
