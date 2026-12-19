"""Optional host-owned frozen reference for first access before a task has requested DACF."""
from hashlib import sha256
import json
import re
from pathlib import Path

from closure import digest
from planner import require

REFERENCE = Path(__file__).with_name('results') / 'certify.jsonl'


def certificate(path, source):
    """Require one unambiguous trusted entry before touching a sidecar or scanning."""
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'duplicate calibration field')
        return obj

    matches = []
    with path.open(encoding='utf-8') as records:
        for line in records:
            row = json.loads(line, object_pairs_hook=unique)
            require(isinstance(row, dict) and isinstance(row.get('source'), str),
                    'invalid calibration record')
            if row['source'] == source:
                matches.append(row)
    require(len(matches) == 1, 'unregistered or ambiguous source')
    ref = matches[0]
    require(isinstance(ref.get('case'), str) and re.fullmatch(r'[a-zA-Z0-9_-]+', ref['case'])
            and type(ref.get('frames')) is int and ref['frames'] > 0
            and isinstance(ref.get('analysis'), list) and len(ref['analysis']) == 2
            and all(type(v) is int and v > 0 for v in ref['analysis'])
            and all(isinstance(ref.get(key), str) and re.fullmatch('[0-9a-f]{64}', ref[key])
                    for key in ('binding', 'keys', 'bgr')), 'invalid calibration')
    return ref


def load_reference(task, media, directory):
    if directory is None:
        return []
    # Untrusted sidecar bytes can only be compared against a trusted source-specific seal.
    # Do not import clocks, gray frames, measurements, answers or evidence from another task.
    media.guard()
    try:
        ref = certificate(REFERENCE, task.grant.source)
        root = Path(directory).resolve(strict=True)
        p = (root / (ref['case'] + '.hashes')).resolve(strict=True)
        n = len(task.pts)
        require(p.is_relative_to(root) and p.is_file() and ref['frames'] == n
                and p.stat().st_size == 32*n and
                ref['binding'] == task.binding and ref['keys'] == digest(media.key)
                and ref['analysis'] == list(task.shared.size), 'foreign reference')
        with p.open('rb') as f:
            data = f.read(32*n+1)
        require(len(data) == 32*n and sha256(data).hexdigest() == ref['bgr'], 'invalid reference')
    except (OSError, ValueError):
        media.guard()
        media.events.append(dict(kind='reference_rejected'))
        return []
    media.guard()
    media.events.append(dict(kind='reference', bytes=len(data), frames=n))
    return [data[i:i+32] for i in range(0, len(data), 32)]
