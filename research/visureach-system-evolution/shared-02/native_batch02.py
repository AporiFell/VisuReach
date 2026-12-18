"""Opt-in 0.6 off-index native batch probe; never used for independent re-decode."""
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from adaptive import insert_once
from seek import route

@contextmanager
def batched(approved):
    if not approved:
        yield
        return
    stage=route.stage
    def adapt(folder,lazy):
        p=stage(folder,lazy)
        fn=p/'index.js'
        s=fn.read_text()
        s=insert_once(s,"      for (const entry of offIndex) {","""      const originals = await nativeBatch(binding, config,
        offIndex.map((entry) => ({source_frame:entry.index,pts:entry.pts})), exec.signal)
      if (originals.length !== offIndex.length) throw new Error('Wrong exact-address count')
      for (const [originalIndex, entry] of offIndex.entries()) {""")
        anchor="const file = await nativeFrame(binding, config, pseudo, exec.signal)"
        s=insert_once(s,anchor,"const file = originals[originalIndex]")
        fn.write_text(s)
        return p
    with patch.object(route,'stage',adapt):yield
