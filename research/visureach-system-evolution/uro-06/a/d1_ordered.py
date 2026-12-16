"""Optional independent D1 control, not part of the U6 A/B/C matrix.

One task and one sequential decoder. At most two native nomination windows
in flight. Only the main thread updates receipts/counters or publishes PNGs.
"""
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import inspect
from pathlib import Path
from textwrap import dedent
from threading import local
from unittest.mock import patch
import d1_fast as d1

D1 = '43f78cd872e0e9c9a77139789568934f7487b4c14ee2fa8ef6f4d1157688d15f'


class WorkerCounters(local):
    def __init__(self):
        self.data = Counter()

    def __getitem__(self,key):
        return self.data[key]

    def __setitem__(self,key,value):
        self.data[key] = value


def split_nomination(measured):
    d1.verify(measured,d1.EW_INDEX)
    closure = inspect.getclosurevars(measured).nonlocals
    native = closure['original_nominate']
    d1.verify(native,d1.NOM)
    src = dedent(inspect.getsource(measured))
    src = d1.change(src,'def measured_nominate(frames, source, disabled=()):',
                        'def measured_nominate(frames, result):')
    src = d1.change(src,'proposals, fg, pair = original_nominate(frames, source, disabled=disabled)',
                        'proposals, fg, pair = result')
    return native,d1.construct(measured,src,closure)


@contextmanager
def activate(mode='joint', *, workers=2, rgb_limit=384<<20):
    if mode not in ('rgb','joint') or type(workers)!=int or workers not in (1,2):
        raise ValueError('only native RGB or joint with one/two workers')
    if type(rgb_limit)!=int or rgb_limit<=0:
        raise ValueError('invalid admission bound')
    if sha256(Path(d1.__file__).read_bytes()).hexdigest()!=D1:
        raise ValueError('wrong D1 source')
    scan_factory,foreground_factory = d1.scan_factory,d1.foreground_factory
    tls = WorkerCounters()

    def ordered(original,stat):
        fast = scan_factory(original,stat)
        captures = inspect.getclosurevars(fast).nonlocals
        prepare,src = captures['prepare'],captures['src']
        start = src.index('                for written, (key, window) in enumerate(missing.items(), 1):')
        end = src.index('                    rows = {name:',start)
        src = src[:start]+'''                for written,key,window,raster,channels in ordered_rows(
                        reader,missing,root,width,height,source,disabled,nominate):
'''+src[end:]
        # The serial native receipt and PNG writing tail is retained verbatim.
        # The generator is explicitly closed on consumer exceptions.
        src = d1.change(src,'            try:\n                for written,key,window,raster,channels in ordered_rows(\n                        reader,missing,root,width,height,source,disabled,nominate):',
          '''            rows_iter = ordered_rows(reader,missing,root,width,height,source,disabled,nominate)
            try:
                for written,key,window,raster,channels in rows_iter:''')
        src = d1.change(src,'                raise\n    # Restore original',
                            '                raise\n            finally:\n                rows_iter.close()\n    # Restore original')

        def ordered_rows(reader,missing,root,width,height,source,disabled,nominate):
            import cv2
            if cv2.getNumThreads()!=1:
                raise ValueError('requires one OpenCV thread configured by outer worker')
            native,consume = split_nomination(nominate)
            size = width*height*3
            stat['worker_limit'] = workers

            def process(records,raster):
                tls.data = Counter()
                frames = prepare(records,raster,width,height)
                result = native(frames,source,disabled=disabled)
                return frames,result,tls.data

            with ThreadPoolExecutor(max_workers=workers) as pool:
                inflight = deque()
                allocated = 0
                todo = iter(enumerate(missing.items(),1))
                next_window = next(todo,None)
                try:
                    while next_window is not None or inflight:
                        while next_window is not None and len(inflight)<workers:
                            number,(key,window) = next_window
                            n = len(window)*size
                            if n>rgb_limit:
                                raise MemoryError('D1 window larger than raw RGB admission budget')
                            if allocated+n>rgb_limit:
                                break  # wait for the oldest window, no sampling change
                            raster,records = {},[]
                            for row in window:
                                i = row['source_frame']
                                pixels = reader.stdout.read(size)
                                if len(pixels)!=size or i in raster:
                                    raise ValueError('missing or duplicate native window address')
                                raster[i] = pixels
                                records.append(row | {'image':str(root/f'{i}.png')})
                            del pixels
                            stat['window_rgb_bytes_peak'] = max(stat['window_rgb_bytes_peak'],n)
                            stat['png_roundtrip_reads_elided'] += len(window)
                            allocated += n
                            inflight.append((number,key,window,raster,n,pool.submit(process,records,raster)))
                            stat['inflight_rgb_peak'] = max(stat['inflight_rgb_peak'],allocated)
                            stat['inflight_peak'] = max(stat['inflight_peak'],len(inflight))
                            next_window = next(todo,None)

                        number,key,window,raster,n,future = inflight.popleft()
                        frames,result,cost = future.result()
                        channels = consume(frames,result)[0]
                        del frames,result,future
                        stat['median_private_workspace_calls'] += cost['median_private_workspace_calls']
                        stat['median_private_workspace_peak'] = max(stat['median_private_workspace_peak'],
                                                                  cost['median_private_workspace_peak'])
                        stat['ordered_windows'] += 1
                        yield number,key,window,raster,channels
                        if raster:
                            raise RuntimeError('RGB handoff not released by serial writer')
                        allocated -= n
                finally:
                    for *_,future in inflight:
                        future.cancel()

        def scan(*args,**kwargs):
            return d1.construct(original,src,dict(stat=stat,ordered_rows=ordered_rows))(*args,**kwargs)
        return scan

    def foreground(original,stat):
        return foreground_factory(original,tls)

    with patch.object(d1,'scan_factory',ordered), patch.object(d1,'foreground_factory',foreground), \
            d1.activate(mode) as metrics:
        yield metrics
