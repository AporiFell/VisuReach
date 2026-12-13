"""Independently audit stored receipt accounting and source ranges."""
from fractions import Fraction
import json
from pathlib import Path

from planner import fixture, digest, encode


def check():
    data = json.loads(Path('trace.json').read_bytes())
    lifecycle = json.loads(Path('lifecycle.json').read_bytes())
    objects, manifest = fixture()
    assert manifest == data['manifest'] and len(encode(manifest)) == data['catalog_bytes']
    assert digest(objects['full']) == manifest['source']
    for section in ['baseline_and_arms', 'single_joint']:
        sig = set()
        for name, rec in data[section].items():
            tickets = {t['id']:t for t in rec['tickets']}
            assert len(tickets) == len(rec['tickets'])
            assert {r['ticket'] for r in rec['claims']} == tickets.keys()
            stats = rec['stats']
            assert stats['started'] == len({t['key'] for t in tickets.values()})
            assert stats['started'] + stats['merged'] + stats['hits'] == len(tickets)
            starts = [t for t in tickets.values() if t['via']=='started']
            assert sum(len(objects[t['object']]) for t in starts) == stats['bytes'] == stats['committed_bytes']
            assert max(len(objects[t['object']]) for t in starts) <= stats['peak_stage'] <= stats['peak_reserved']
            for r in rec['claims']:
                t = tickets[r['ticket']]
                o = r['observation']
                assert t['request']==r['request'] and t['state']=='ready'
                assert digest(objects[t['object']]) == t['sha256']
                a,b = o['byte_range']
                block = objects['full'][a:b]
                header, raw = block.split(b'\n',1)
                anchor = json.loads(header)['anchor']
                assert anchor == o['anchor']
                assert type(anchor['pts']) is int and type(anchor['stream']) is int
                assert o['parent']==manifest['source'] and digest(block)==o['track_sha256']
                assert digest(raw)==o['payload_sha256']
                assert t['object'] in ['full', str(anchor['stream'])]
                view = o['view']
                for i, t0 in enumerate(map(Fraction,o['span'])):
                    assert t0 == (anchor['pts']+i*anchor['duration'])*Fraction(anchor['time_base'])
                    assert t0 == (view['pts']+i*view['duration'])*Fraction(view['time_base'])+Fraction(view['source_offset'])
            obs = [{k:v for k,v in r.items() if k != 'ticket'} for r in rec['claims']]
            assert digest(encode(obs)) == rec['proof_set_sha256']
            sig.add(rec['proof_set_sha256'])
            print(section, name, len(tickets), len(obs), stats['bytes'], stats['started'],
                  stats['merged'], stats['hits'], stats['peak_stage'])
        assert len(sig) == 1
    assert len(lifecycle)==13
    for case, rec in lifecycle.items():
        if case=='single_flight':
            assert rec['states']==['ready']*8 and rec['stats']['started']==1
            continue
        ready = set()
        for t in rec['tickets']:
            assert t['state']!='pending'
            if t['state']=='ready':
                assert t['sha256']==digest(objects[t['object']])
                ready.add((t['key'],t['object']))
            else:
                assert 'sha256' not in t
        assert sum(len(objects[k]) for _,k in ready)==rec['stats']['committed_bytes']
    print('Verified accounting, parent byte ranges, rational anchors and ticket outcomes.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    check()
