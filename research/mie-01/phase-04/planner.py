"""P4: offline acquisition policies over deterministic synthetic records."""
from fractions import Fraction as Q
from hashlib import sha256, shake_256
import json

# Index, type, language, integer origin, ticks per second, duration, synthetic payload bytes.
TRACKS = [
    (0, 'video', 'und', 450000, 90000, 360000, 65536),
    (1, 'audio', 'en', 270000, 48000, 144000, 12288),
    (2, 'audio', 'zh', 278400, 48000, 144000, 12288),
    (3, 'subtitle', 'zh', 5375, 1000, 2750, 384),
    (4, 'subtitle', 'en', 5500, 1000, 2200, 320),
]
NEEDS = {'dialogue': ['subtitle'], 'summary': ['audio'], 'event': ['video'],
         'joint': ['video', 'audio'], 'subtitles': ['subtitle'], 'screen_text': ['video']}
TRACE = [[('A', what, 'zh') for what in NEEDS],
         [('A', 'dialogue', 'zh'), ('B', 'subtitles', 'zh'), ('B', 'summary', 'en')]]


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()


def digest(data):
    return sha256(data).hexdigest()


def fixture():
    objects, index = {}, {}
    whole = bytearray(b'MIE04-fixture-v1\n')
    for stream, kind, lang, pts, hz, dur, size in TRACKS:
        key = str(stream)
        payload = shake_256(f'p4-{key}'.encode()).digest(size)
        anchor = dict(stream=stream, pts=pts, time_base=f'1/{hz}', duration=dur)
        record = encode(dict(anchor=anchor, kind=kind, lang=lang, size=size))+b'\n'+payload
        index[key] = dict(anchor=anchor, offset=len(whole), length=len(record),
                          kind=kind, lang=lang, sha256=digest(record))
        objects[key] = record
        whole.extend(record)
    objects['full'] = bytes(whole)
    return objects, dict(source=digest(whole), tracks=index, revision='synth-1')


def plan(intent, lang, manifest, capability='independent', allow_full=False,
         channels=None, probe='ok', explicit=None):
    if probe != 'ok':
        return dict(state=probe, fetch=[])
    if capability == 'unknown':
        return dict(state='capability_unknown', fetch=[])
    selected = []
    for kind in NEEDS[intent] if channels is None else channels:
        tracks = [(k, t) for k,t in manifest['tracks'].items() if t['kind'] == kind]
        if not tracks:
            return dict(state='missing_track', missing=kind, fetch=[])
        matches = [k for k,t in tracks if t['lang'] == lang or kind == 'video']
        if explicit and kind in explicit:
            matches = [k for k,t in tracks if k == str(explicit[kind])]
            if not matches:
                return dict(state='invalid_selection', fetch=[])
        if not matches:
            return dict(state='language_mismatch', fetch=[])
        selected.append(min(matches, key=int))
    if capability != 'independent':
        if capability != 'container_only' or not allow_full:
            return dict(state='unsupported', requested=selected, fetch=[])
        return dict(state='approved_full', requested=selected, fetch=['full'])
    return dict(state='selected', requested=selected, fetch=selected)


def subtitle_result(items, query, checked=True, failed=False):
    if not checked:
        return 'not_checked'
    if failed:
        return 'failed'
    if not items:
        return 'checked_empty'
    if not any(x.strip() for x in items):
        return 'blank'
    return 'hit' if any(query.casefold() in x.casefold() for x in items) else 'no_match'


def evidence(data, manifest, key, whole=False):
    """Validate exact record and model a local view rebased to zero on a 720 kHz grid."""
    row = manifest['tracks'][key]
    if whole:
        assert digest(data) == manifest['source']
        data = data[row['offset']:row['offset']+row['length']]
    assert digest(data) == row['sha256'] and len(data) == row['length']
    header, payload = data.split(b'\n', 1)
    h = json.loads(header)
    a = h['anchor']
    assert len(payload) == h['size'] and a == row['anchor'] and a['stream'] == int(key)
    assert (h['kind'], h['lang']) == (row['kind'], row['lang'])
    base = Q(a['time_base'])
    origin = a['pts']*base
    stop = origin + a['duration']*base
    local_ticks = (stop-origin)*720000
    assert local_ticks.denominator == 1
    view = dict(stream=0, pts=0, duration=int(local_ticks), time_base='1/720000',
                source_offset=str(origin), transform='synthetic_rebase_no_transcode')
    restored = [(Q(view['source_offset']) + n*Q(view['time_base']))/base
                for n in (view['pts'], view['pts']+view['duration'])]
    assert restored == [a['pts'], a['pts']+a['duration']]
    return dict(parent=manifest['source'], track_sha256=digest(data), byte_range=[row['offset'], row['offset']+len(data)],
                anchor=a, view=view, span=[str(origin), str(stop)], mapping='verified_fixture',
                payload_sha256=digest(payload), kind=h['kind'], lang=h['lang'])


def relation(left, right, conflicting=False):
    if left['parent'] != right['parent'] or any(x['mapping'] != 'verified_fixture' for x in (left,right)):
        return 'unresolved'
    a,b = map(Q, left['span'])
    c,d = map(Q, right['span'])
    if not (a < b and c < d and max(a,c) < min(b,d)):
        return 'no_overlap'
    return 'conflict' if conflicting else 'time_overlap_only'
