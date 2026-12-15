"""Generate a disposable research arm; never edit a checkout's runtime."""
from pathlib import Path
from adapt import build as archive, replace

CAP = 1048576


def build(out, arm):
    assert arm in {'A', 'B'}
    dest = out / arm
    dest.mkdir()
    plugin = archive(dest, 'original')
    if arm == 'A':
        return plugin
    script = plugin / 'python/evidence.py'
    js = plugin / 'integration.js'
    index = plugin / 'index.js'
    old = script.read_text()
    parser = old[old.index('    def second(stamp):'):old.index('\n\ndef crop(args):')]
    replace(script, parser, '''    value = parse10(args, kind, stream, offset, srt)
    if kind == "subtitle" and srt and len(srt) <= CAP10:
        try:
            packet = json.dumps([stream, offset, srt], ensure_ascii=False, allow_nan=False).encode()
            if len(packet) <= CAP10:
                with transport10.open("xb") as channel:
                    channel.write(packet)
        except (OSError, ValueError):
            pass  # original result already exists; no second extraction
    return value


def parse10(args, kind, stream, offset, srt):
''' + parser)
    # Only our private IPC file beside request.json, not a new tool parameter.
    anchor = '    selector = "s:0" if kind == "subtitle" else "a:0"'
    replace(script, anchor, '''    if kind == "subtitle" and CAP10 and transport10.exists():
        try:
            packet = transport10.read_bytes()
            if len(packet) <= CAP10 and sha256(packet).hexdigest() == expected10:
                stream, offset, srt = json.loads(packet)
                return parse10(args, kind, stream, offset, srt)
        except (OSError, ValueError, TypeError):
            pass
''' + anchor)
    anchor = '    request = json.loads(args.request.read_text(encoding="utf-8"))'
    replace(script, anchor, anchor + '''
    global transport10, CAP10, expected10
    transport10 = args.request.with_suffix(".sheet")
    CAP10 = request.pop("_cap10", 0)
    expected10 = request.pop("_digest10", None)
''')
    assert script.read_text().count(parser) == 1
    # No hidden per-client knobs: only the private experiment harness sets capacity.
    js.write_text("import {appendFileSync} from 'node:fs'\n" + js.read_text())
    replace(js, '      await writeFile(request, JSON.stringify(args))\n      return await backend.worker(operation, request, exec.signal)',
            r'''      if (operation !== 'text' || !binding.taskId || args.channel === 'asr') {
        await writeFile(request, JSON.stringify(args))
        return await backend.worker(operation, request, exec.signal)
      }
      const task = binding.taskId
      const key = JSON.stringify([task, binding.manifest.video_sha256, args.source,
        '0:s:0', args.ffprobe, args.ffmpeg, process.env.CDE_EXTRACTOR])
      const cap = Math.min(1048576, Number(process.env.P10_CAP ?? 1048576))
      const file = join(folder, 'request.sheet')
      let prior = binding.sheet10
      if (prior?.key !== key || prior.packet.length > cap) prior = undefined
      binding.sheet10 = undefined
      if (prior) {
        try { await writeFile(file, prior.packet, {flag:'wx'}) }
        catch { prior = undefined }
      }
      await writeFile(request, JSON.stringify({...args, _cap10:cap, _digest10:prior?.hash}))
      const value = await backend.worker(operation, request, exec.signal)
      if (!exec.signal?.aborted && binding.taskId === task) {
        if (prior) binding.sheet10 = prior
        else try {
          const packet = await readFile(file)
          if (packet.length > 0 && packet.length <= cap) {
            JSON.parse(packet.toString('utf8'))
            binding.sheet10 = {key, packet, hash:createHash('sha256').update(packet).digest('hex')}
          }
        } catch { /* missing, failed or oversized: use the original response */ }
      }
      appendFileSync(process.env.CDE_EVENTS, JSON.stringify({
        replay:!!prior, packet:binding.sheet10?.packet.length ?? 0, cap
      })+'\n')
      return value''')
    replace(index, '        binding.taskId = taskId', '        binding.sheet10 = undefined\n        binding.taskId = taskId')
    return plugin
