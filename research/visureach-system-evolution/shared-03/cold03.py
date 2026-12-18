"""Optional host-owned frozen reference for first access before a task has requested DACF."""
from hashlib import sha256
import json
from pathlib import Path

from closure import digest
from planner import require

REFERENCE = Path(__file__).with_name('results') / 'certify.jsonl'


def load_reference(task, media, directory):
    if directory is None:
        return []
    # Untrusted sidecar bytes can only be compared against a trusted source-specific seal.
    # Do not import clocks, gray frames, measurements, answers or evidence from another task.
    media.guard()
    refs = {r['source']: r for r in map(json.loads, REFERENCE.read_text().splitlines())}
    ref = refs.get(task.grant.source)
    if not ref:
        return []
    try:
        root = Path(directory).resolve(strict=True)
        p = (root / (ref['case'] + '.hashes')).resolve(strict=True)
        n = len(task.pts)
        require(p.is_relative_to(root) and p.is_file() and p.stat().st_size == 32*n and
                ref['binding'] == task.binding and ref['keys'] == digest(media.key)
                and ref['analysis'] == list(task.shared.size), 'foreign reference')
        with p.open('rb') as f:
            data = f.read(32*n+1)
        require(len(data) == 32*n and sha256(data).hexdigest() == ref['bgr'], 'invalid reference')
    except (OSError, ValueError):
        media.events.append(dict(kind='reference_rejected'))
        return []
    media.guard()
    media.events.append(dict(kind='reference', bytes=len(data), frames=n))
    return [data[i:i+32] for i in range(0, len(data), 32)]
