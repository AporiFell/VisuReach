// Included only in an instrumented, temporary copy of the exact 0.6 host.
// This is a fresh decode from the authorized source file, not the delivery cache.
async function proofBatch(binding, config, addresses, folder, signal) {
  const mode = config.longProof;
  if (!['forward','grouped'].includes(mode) || addresses.length > 16) return new Map();
  const timeline = await sourceTimeline(binding,config,signal);
  const byOrdinal = new Map();
  for (const {frame,cite} of addresses) {
    const row = timeline[frame.source_frame];
    if (!row || row.pts !== frame.pts || frame.time_base !== binding.manifest.time_base ||
        frame.source_frame !== cite.source_frame) return new Map();
    const already = byOrdinal.get(frame.source_frame);
    if (already && already.hash !== cite.png_sha256) return new Map();
    byOrdinal.set(frame.source_frame,{...row,hash:cite.png_sha256});
  }
  const rows = [...byOrdinal.values()].sort((a,b)=>a.index-b.index);
  const groups = [];
  for (const r of rows) {
    const prior = groups.at(-1);
    if (!prior || (mode==='grouped' && r.seconds-prior[0].seconds>3)) groups.push([r]);
    else prior.push(r);
  }
  const result = new Map();
  for (const [j,group] of groups.entries()) {
    const seek = mode==='grouped' && group[0].seconds-binding.manifest.start>=30;
    const key = seek ? timeline.slice(0,group[0].index+1).findLast(p=>p.key) : null;
    const begins = seek ? Math.max(0, (key?.seconds ?? group[0].seconds-3)-binding.manifest.start) : null;
    const sel = group.map(r=>`eq(${seek ? 'pts' : 'n'}\\,${seek ? r.pts : r.index})`).join('+');
    const output = join(folder,`independent_${j}_%03d.png`);
    await assertSource(binding);
    appendFileSync(join(HERE,'proof-events'),JSON.stringify({event:'attempt',seek,count:group.length})+'\n');
    try {
      const {stderr} = await run(config.ffmpegPath || 'ffmpeg', [
        '-v','info','-xerror', ...(seek ? ['-ss',String(begins)] : []), '-copyts','-noautorotate',
        '-i',binding.manifest.video_path,'-map','0:v:0','-vf',`select=${sel},showinfo=checksum=0,format=rgb24`,
        '-fps_mode','passthrough','-start_number','0','-frames:v',String(group.length),'-y',output,
      ],signal,folder);
      const base = /config in time_base: ([\d/]+)/.exec(stderr)?.[1];
      const actualPts = [...stderr.matchAll(/\bpts:\s*(-?\d+)\s+pts_time:/g)].map(m=>Number(m[1]));
      if (base!==binding.manifest.time_base || actualPts.length!==group.length ||
          actualPts.some((p,i)=>p!==group[i].pts)) throw new Error('independent address disagreement');
      for (const [i,r] of group.entries()) {
        const path = join(folder,`independent_${j}_${String(i).padStart(3,'0')}.png`);
        const bytes = await readFile(path);
        if (createHash('sha256').update(bytes).digest('hex')===r.hash &&
            bytes.readUInt32BE(16)===binding.manifest.probe.width &&
            bytes.readUInt32BE(20)===binding.manifest.probe.height) result.set(r.index,path);
      }
      await assertSource(binding);
      signal?.throwIfAborted();
      appendFileSync(join(HERE,'proof-events'),JSON.stringify({event:'checked',seek,count:group.length})+'\n');
    } catch (err) {
      for (const r of group) result.delete(r.index);
      signal?.throwIfAborted();
      appendFileSync(join(HERE,'proof-events'),JSON.stringify({event:'reject',seek,count:group.length})+'\n');
    }
  }
  return result;
}
