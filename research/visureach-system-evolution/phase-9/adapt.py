"""Construct disposable rc.5 trees. No writes to the repository or installed runtimes."""
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RC = '9b3a8d97fe67678a9011972bb0f298f8e5470bbf'
EW = '323df669bb806984e18c25b3a75756504d646491'
PL = '9e212088c930bce2e02d24ef74dbc337ab0a0726'
PLUGIN = 'video_observer_offline060'


def replace(path, before, after):
    text = path.read_text()
    assert text.count(before)==1, (path, before)
    path.write_text(text.replace(before,after))


def build(root, arm):
    dest = root/arm
    dest.mkdir()
    tar = subprocess.check_output(['git','-C', ROOT,'archive', RC, PLUGIN])
    subprocess.run(['tar','-x','-C',dest],input=tar,check=True)
    p = dest/PLUGIN
    if arm=='original':
        return p
    shutil.copy(HERE/'transfer.mjs',p)
    index = p/'index.js'
    ext = p/'integration.js'
    if arm in ('clock','stale','truncate','limit','combined'):
        shutil.copy(HERE/'clock9.py',p/'python')
        for name in ('index_video.py','ic01_bridge.py'):
            script=p/'python'/name
            replace(script,'if __name__ == "__main__":\n    main()',
                    'if __name__ == "__main__":\n    import clock9\n    main()\n    clock9.publish()')
        replace(index,'  const buildInStage = async () => {','  let cdeClock\n  const buildInStage = async () => {')
        key="(argv, s) => run(resolvePython(config), argv, s, HERE, config.ffmpegPath),\n          config,\n          'index_full'"
        replace(index,key,key.replace('ffmpegPath),','ffmpegPath).then(r=>{ cdeClock ??= captureClock(r.stderr); return r }),'))
        key='await run(resolvePython(config), argv, signal, HERE, config.ffmpegPath)'
        replace(index,'        '+key+'\n      }','        cdeClock = captureClock(('+key+').stderr)\n      }')
        replace(index,'return { ...(await load()), reused }','return { ...(await load()), reused, cdeClock }')
        replace(index,'catalog, wave, evidence, reused } = await indexVideo','catalog, wave, evidence, reused, cdeClock } = await indexVideo')
        replace(index,'activeBindings.set(exec.agent.session, {\n        manifest,','activeBindings.set(exec.agent.session, {\n        manifest, cdeClock,')
        replace(index,'  if (binding.timeline !== undefined) return binding.timeline',
                '''  if (binding.timeline !== undefined) return binding.timeline
  const forwarded = propagate(binding)
  if (forwarded) return (binding.timeline = forwarded)''')
        index.write_text("import { captureClock, propagate } from './transfer.mjs'\n"+index.read_text())
    if arm in ('export','entries','combined'):
        worker=p/'python/evidence.py'
        replace(worker,'    def second(stamp):','''    if kind == "subtitle" and args.get("export9"):
        return {"srt":srt,"stream":stream,"source_time_offset":offset}
    def second(stamp):''')
        replace(ext,'  async function compute(binding, exec, operation, args) {','''  async function compute(binding, exec, operation, args) {
    const run = a => originalWorker(binding, exec, operation, a)
    return operation==='text' ? textQuery(binding,args,run,exec.signal) : run(args)
  }
  async function originalWorker(binding, exec, operation, args) {''')
        ext.write_text("import { textQuery } from './transfer.mjs'\n"+ext.read_text())
    if arm in ('batch','group','combined'):
        from batch import patch
        patch(p,replace)
    return p
