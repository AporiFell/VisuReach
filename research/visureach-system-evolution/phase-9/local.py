"""Supplementary local source flow and audio preparation checks, no network or model."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter
from adapt import replace,HERE
from media import call,sha


def instrument(plugin):
    shutil.copy(HERE/'transfer.mjs',plugin)
    for file in ['index.js','integration.js']:
        p=plugin/file
        p.write_text("import {emit as record9} from './transfer.mjs'\n"+p.read_text())
    p=plugin/'index.js'
    replace(p,'async function sha256File(path) {',"""async function sha256File(path) {
  if (path===process.env.CDE_LOCAL) record9({sourceRead:true})""")
    p=plugin/'integration.js'
    replace(p,'      const items = result.items?.filter((r) => !a.query',
            '      const before9=performance.now()\n      const items = result.items?.filter((r) => !a.query')
    replace(p,'      return {\n        ...result,\n        ...(items ? page(items, a) : {}),',
            '''      const page9=items ? page(items, a) : {}
      record9({keyword_page_ms:performance.now()-before9})
      return {
        ...result,
        ...page9,''')

def audio(root):
    filters=subprocess.check_output(['ffmpeg','-hide_banner','-filters'],text=True)
    result=dict(whisper_filter=' whisper ' in filters,backend_commands=[
        k for k in ('whisper','whisper-cli','whisper.cpp','yt-dlp') if shutil.which(k)],
        python_modules=[k for k in ('whisper','faster_whisper','yt_dlp') if importlib.util.find_spec(k)],
        model_configured=False,tests=[])
    for start in (0,1,2):
        before=perf_counter()
        pcm=call('ffmpeg','-v','error','-ss',str(start),'-i',root/'media/text.mkv','-map','0:a:0',
                 '-af','atrim=duration=2,asetpts=PTS-STARTPTS,aresample=16000','-ac','1','-f','s16le','-')
        assert len(pcm)==64000
        result['tests'].append(dict(start=start,ms=round((perf_counter()-before)*1000,3),samples=len(pcm)//2,sha=sha(pcm)))
    return result


if __name__=='__main__':
    from observe import Lab,queries
    root,out,ew,pl=map(lambda p:Path(p).resolve(),sys.argv[1:])
    lab=Lab(root,out,ew,pl)
    results=[lab.run('local',arm,'text',requests=queries(2)) for arm in ('original','entries')]
    assert results[0]['signature']==results[1]['signature']
    (out/'audio.json').write_text(json.dumps(audio(root)))
