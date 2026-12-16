"""Freeze Video-MME v1 media IDs without reading questions, answers, or outcomes.
Local archive tail inputs use curl headers and body; no downloading in evaluator.
"""
import argparse, hashlib, json, re, tempfile, zipfile
from pathlib import Path

REV = 'ead1408f75b618502df9a1d8e0950166bf0a2a0b'
META_SHA = '7fffab8ed38ecc2f9f0eca4c44d8a11636f0ee96116ede83580c8b9ae0faf986'
SALT = 'URO-03-Video-MME-v1-2026-12-16'
MEDIA_CAP = 128*1024**2
COUNTS = {'short': 6, 'medium': 7, 'long': 7}
TAIL_RANGE = re.compile(r'(?im)^content-range: bytes (\d+)-(\d+)/(\d+)')
MEMBER = re.compile(r'data/([a-zA-Z0-9_-]{11,13})\.mp4')

def read_directory(path):
    s,e,size = map(int, TAIL_RANGE.findall(path.with_suffix('.headers').read_text())[-1])
    tail = path.read_bytes()
    if len(tail) != e+1-s or e!=size-1:
        raise ValueError('truncated archive directory')
    with tempfile.TemporaryFile() as f:
        f.seek(s); f.write(tail); f.flush()
        with zipfile.ZipFile(f) as archive:
            return {m[1]: (x.file_size, x.compress_size, x.CRC, x.header_offset, size)
                    for x in archive.infolist() if (m:=MEMBER.fullmatch(x.filename))}

def freeze(meta, tails):
    import pyarrow.parquet as pq
    if hashlib.sha256(meta.read_bytes()).hexdigest()!=META_SHA:
        raise ValueError('metadata does not match frozen revision')
    rows = pq.ParquetFile(meta).read(columns=['video_id','videoID','duration','question_id']).to_pylist()
    by_video = {}
    for r in rows:
        row = by_video.setdefault(r['videoID'], [r['video_id'],r['duration'],[]])
        if row[:2]!=[r['video_id'],r['duration']]:
            raise ValueError('inconsistent video grouping')
        row[2].append(r['question_id'])
    assert len(rows)==2700 and len(by_video)==900 and all(len(r[2])==3 for r in by_video.values())
    all_members = {}
    for i in range(1,21):
        chunk = f'{i:02}'
        for media, data in read_directory(tails/f'{chunk}.zip').items():
            if media in all_members: raise ValueError('duplicate archive member')
            all_members[media]=(chunk, *data)
    if set(by_video) - set(all_members):
        raise ValueError('official media member inventory incomplete')
    chosen, eligible = [], {}
    for group, n in COUNTS.items():
        ids = [x for x,y in by_video.items() if y[1]==group and max(all_members[x][1:3]) <= MEDIA_CAP]
        eligible[group] = len(ids)
        ordered = sorted(ids, key=lambda x: hashlib.sha256(f'{SALT}:{x}'.encode()).digest())
        if len(ordered)<n: raise ValueError(f'insufficient {group} items')
        for vid in ordered[:n]:
            chunk, plain, compressed, crc, offset, size = all_members[vid]
            chosen.append(dict(video_id=by_video[vid][0], media_id=vid, duration=group,
                               questions=sorted(by_video[vid][2]), chunk=chunk,
                               bytes=plain, compressed_bytes=compressed, crc32=f'{crc:08x}',
                               header_offset=offset, archive_bytes=size))
    return dict(revision=REV, full_videos=len(by_video), full_questions=len(rows), split='test',
                metadata_sha256=META_SHA, sample_requires_media_cap_bytes=MEDIA_CAP, salt=SALT,
                eligible=eligible, selection=chosen)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('meta',type=Path);p.add_argument('tails',type=Path)
    args=p.parse_args(); print(json.dumps(freeze(args.meta,args.tails),indent=2))
