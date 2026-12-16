// Inserted only in a temporary research copy of the locked 0.6 plugin.
// Called from indexVideo after regular-file, SHA and withdrawn-source checks.
async function clockBinding(config, absolute, digest, signal) {
  if (digest !== config.uroPin) throw new Error('Stale authorized source')
  let stdout
  if (config.clockSha) {
    const payload = await readFile(join(HERE,'..','exact-clock.json'))
    if (createHash('sha256').update(payload).digest('hex') !== config.clockSha)
      throw new Error('Clock handoff mismatch')
    stdout = payload.toString('utf8')
    appendFileSync(join(HERE, 'spawns'), 'imported_clock\n')
  } else ({ stdout } = await run(ffprobeFor(config), [
    '-v','error','-protocol_whitelist','file','-select_streams','v','-show_frames',
    '-show_entries','stream=index,width,height,time_base:stream_side_data=rotation:frame=key_frame,pts,pts_time,duration_time,pkt_duration_time,width,height',
    '-of','json',absolute,
  ], signal, HERE))
  const { streams, frames } = JSON.parse(stdout)
  const s = streams[0]
  if (streams.length !== 1 || s.index !== 0 || !frames?.length ||
      !/^[1-9]\d*\/[1-9]\d*$/.test(s.time_base) || s.side_data_list?.some(x => x.rotation)) {
    throw new Error('Unsupported exact source')
  }
  const timeline = frames.map((f, index) => {
    const seconds = Number(f.pts_time)
    if (f.width !== s.width || f.height !== s.height ||
        !Number.isSafeInteger(f.pts) || !Number.isFinite(seconds) ||
        (index && (f.pts <= frames[index-1].pts || seconds <= Number(frames[index-1].pts_time)))) {
      throw new Error('Unstable dimensions or incomplete/ambiguous source clock')
    }
    return { index, pts: f.pts, seconds, key: f.key_frame === 1 }
  })
  const last = frames.at(-1)
  const duration = Number(last.duration_time ?? last.pkt_duration_time)
  if (!(duration > 0 && Number.isFinite(duration))) throw new Error('Missing last-frame duration')
  const start = timeline[0].seconds, end = timeline.at(-1).seconds + duration
  const manifest = {
    clock_only: true, video_sha256: digest, video_path: absolute, probe: s,
    time_base: s.time_base, start, end, duration_seconds: end-start,
    source_frame_count: timeline.length, sampling: { status: 'NOT_SAMPLED' },
    native_dir: join(cacheRoot(config), 'uro-clock', digest, 'native')
  }
  await assertSource({ manifest })
  return { manifest, timeline, reused: false }
}
