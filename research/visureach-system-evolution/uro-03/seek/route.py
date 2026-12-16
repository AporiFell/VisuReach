"""Research-only lazy open for Checkpoint.run. No installed plugin changes."""
from pathlib import Path
from hashlib import sha256
import json
import os
import shutil
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "aks-l-qcsf6"))
from checkpoint import Checkpoint, LiveMCP, require, source_digest
from live_mcp import PLUGIN, TREE, REPO
if __package__:
    from .lease import Plan
else:
    from lease import Plan


def stage(folder, lazy):
    """Both arms run an actual pinned MCP copy; instrument spawn identically."""
    def git(*args):
        return subprocess.check_output(["git", "-C", REPO, *args], text=True).strip()
    require(git("rev-parse", "HEAD:"+PLUGIN) == TREE and
            not git("status","--porcelain","--untracked-files=all","--",PLUGIN), "plugin drift")
    plugin = folder / "plugin"
    plugin.mkdir()
    # Only git-tracked immutable inputs; no ignored operator files.
    for name in git("ls-tree","-r","--name-only",TREE).splitlines():
        out = plugin / name
        out.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(REPO / PLUGIN / name, out)
    index = plugin / "index.js"
    code = index.read_text()

    def change(old, new, n=1):
        nonlocal code
        require(code.count(old) == n, "research patch drift: "+old)
        code = code.replace(old, new)

    change("import { createReadStream,", "import { appendFileSync, createReadStream,")
    change("let stdout = ''", """if (child.pid) appendFileSync(join(HERE, 'spawns'), (
      argv.includes(INDEXER) ? 'index' : argv.includes('-show_entries') ? 'clock' :
      argv.includes('-vf') ? 'decode' : 'other') + '\\n')
    let stdout = ''""")
    # Symmetric instrumentation: actual FFmpeg frames decoded (incl. buffered
    # frames), packets read, and encodes. No showinfo inserted before selection.
    change("const child = spawn(command, argv, {", """if (argv.includes('-vf')) {
      const at = argv.findIndex(x=>x==='-loglevel' || x==='-v')
      if (at >= 0) argv[at+1]='verbose'
      argv.unshift('-nostats')
    }
    const child = spawn(command, argv, {""")
    change("resolvePromise({ stdout, stderr })", r"""if (argv.includes('-vf')) {
      const input = /Input stream #0:0 \(video\): (\d+) packets read .*?; (\d+) frames decoded; (\d+) decode errors;/.exec(stderr)
      const encoded = /Output stream #0:0 \(video\): (\d+) frames encoded;/.exec(stderr)
      const seconds = argv.includes('-ss') ? Number(argv[argv.indexOf('-ss')+1]) : null
      appendFileSync(join(HERE,'decode.jsonl'),JSON.stringify({seconds,
        packets: input ? Number(input[1]) : null, decoded: input ? Number(input[2]) : null,
        errors: input ? Number(input[3]) : null, encoded: encoded ? Number(encoded[1]) : 0})+'\n')
    }
    resolvePromise({ stdout, stderr })""")
    change("const begins = Math.max(0, rows[0].seconds - binding.manifest.start - 3)",
           """let begins = Math.max(0, rows[0].seconds - binding.manifest.start - 3)
  if (config.keyHint) {
    const key = timeline.slice(0,indices[0]+1).reverse().find(x => x.key)
    if (key) begins = Math.max(0, key.seconds - binding.manifest.start)
  }
  // Negative control: genuinely seek beyond requested PTS; the unmodified
  // received-count and PTS checks must reject that attempt and fall back.
  if (config.faultOrdinal === indices[0]) begins = rows[0].seconds - binding.manifest.start + 1
  appendFileSync(join(HERE,'spawns'),'seek_attempt\\n')""")
    change("await binding.ledger.append({event:'source_decode_window'",
           "appendFileSync(join(HERE,'spawns'),'seek_accepted\\n')\n    await binding.ledger.append({event:'source_decode_window'")
    change("if (existsSync(target)) return target", "if (existsSync(target)) { appendFileSync(join(HERE,'spawns'),'png_hit\\n'); return target }")
    if lazy:
        change("async function indexVideo(config, videoPath, signal) {",
               (HERE/"clock.js").read_text()+"\nasync function indexVideo(config, videoPath, signal, defer) {")
        change("const root = cacheRoot(config)\n  // The cache key",
               "if (defer) return clockBinding(config, absolute, digest, signal)\n"
               "  const root = cacheRoot(config)\n  // The cache key")
        change("const { manifest, catalog, wave, reused } = await indexVideo(config, args.path, exec.signal)",
               """const prior = activeBindings.get(exec.agent.session)
      if (prior) await assertSource(prior)
      const { manifest, catalog, wave, reused, timeline } = await indexVideo(config, args.path, exec.signal, !prior)
      if (prior && (prior.manifest.video_sha256 !== manifest.video_sha256 ||
          prior.manifest.video_path !== manifest.video_path || prior.manifest.time_base !== manifest.time_base ||
          prior.manifest.source_frame_count !== manifest.source_frame_count ||
          manifest.pool.some(r => prior.timeline[r.source_frame]?.pts !== r.pts))) {
        throw new Error('Cannot promote mismatched revision/clock')
      }
      if (prior?.manifest.clock_only && config.retainNative) {
        if (prior.manifest.probe.width !== manifest.probe.width || prior.manifest.probe.height !== manifest.probe.height)
          throw new Error('Changed native dimensions')
        manifest.native_dir = prior.manifest.native_dir
      }""")
        change("catalogByFrame: catalogIndex(catalog),",
               "catalogByFrame: catalog && catalogIndex(catalog), timeline: timeline ?? prior?.timeline,")
        change("const counts = Object.entries(manifest.nomination_counts)",
               """if (manifest.clock_only) return { clock_only: true, sha: manifest.video_sha256,
        shape: [manifest.probe.width, manifest.probe.height], base: manifest.time_base,
        frames: timeline.length }
      const counts = Object.entries(manifest.nomination_counts)""")
        required = "required: ['video_sha256', 'duration_seconds', 'width', 'height', 'catalog_frames']"
        change(required, "oneOf: [{" + required + "}, {required: ['clock_only','sha','shape','base','frames']}]")
        change("text: `Video bound:", "text: value.clock_only ? JSON.stringify(value) : `Video bound:")
        change("join(dirname(binding.manifest.catalog_path), 'native')",
               "binding.manifest.native_dir ?? join(dirname(binding.manifest.catalog_path), 'native')", 2)
        change("const byId = new Map(binding.manifest.pool.map", "const byId = binding.manifest.clock_only ? new Map() : new Map(binding.manifest.pool.map")
        change("const byPts = new Map(binding.manifest.pool.map", "const byPts = binding.manifest.clock_only ? new Map() : new Map(binding.manifest.pool.map")
        change("const catalogRows = new Map(binding.catalog.frames.map", "const catalogRows = binding.manifest.clock_only ? new Map() : new Map(binding.catalog.frames.map")
        change("source_frame: entry.index,\n          in_catalog: false,",
               "source_frame: entry.index,\n          in_catalog: binding.manifest.clock_only ? null : false,")
        change("in_catalog: frame.in_catalog ?? true,", "in_catalog: frame.in_catalog === undefined ? true : frame.in_catalog,")
        change("+ '(direct source PTS, outside the coarse index)'",
               "+ (binding.manifest.clock_only ? '(direct source PTS, index not computed)' : '(direct source PTS, outside the coarse index)')")
        # The private clock-first host only accepts trusted direct operations before a second,
        # standard video_open. No catalogue surrogate or zero-row discovery response.
        transport = plugin/"mcp_stdio.js"
        code_js = transport.read_text()
        gate = "const value = await tool.execute(args, exec)"
        require(code_js.count(gate)==1, "transport drift")
        transport.write_text(code_js.replace("async function dispatch(", "let clockOnly = true\nasync function dispatch(")
            .replace(gate, """if (clockOnly && !['video_open','observation_goal','delivery_request','claim_verify'].includes(tool.name))
      throw new Error('Index required')
    const value = await tool.execute(args, exec)
    if (tool.name === 'video_open') clockOnly = !!value.clock_only"""))
    index.write_text(code)
    return plugin


class Demand(LiveMCP):
    """Serialize opening, promotion, native delivery and claim checks on one session."""
    def __init__(self, cp, lazy):
        super().__init__(cp.path, cp.grant["source"], cp.root)
        self.lazy = lazy
        self.owner = cp
        self.authorized = cp._valid
        self.direct = self.clock_only = False
        self.attest = []
        self._stats.update(index_starts=0, promotions=0, clock_opens=0, initial_open_ns=0,
                           promotion_ns=0, starts=[], open_gate=0)

    def _open(self, req):
        self._validate(req)
        require(self.authorized(req), "access revoked")
        start = perf_counter_ns()
        if self._proc is not None:
            require(self._stats["opens"] == 1, "broken session")
            if self.clock_only and not self.direct:
                self._tool("video_open", path=str(self.path))
                self._validate(req)
                require(self.authorized(req), "access revoked")
                self.clock_only = False
                self._stats["promotions"] += 1
                self._stats["promotion_ns"] += perf_counter_ns() - start
            return
        defer = self.direct and self.lazy
        folder = Path(self._folder.name)
        plugin = stage(folder, defer)
        if not defer:
            metadata = json.loads(subprocess.check_output([
                "ffprobe","-v","error","-select_streams","v","-show_entries",
                "stream=index,time_base,width,height","-of","json",self.path]))
            info, = metadata["streams"]
            require(info["index"] == 0, "unsupported stream")
            self.time_base, self.shape = info["time_base"], (info["width"],info["height"])
            self._stats["open_gate"] = 1
        config = folder / "host.json"
        config.write_text(json.dumps(dict(pythonPath=sys.executable, ffmpegPath=shutil.which("ffmpeg"),
                              cacheDir=str(folder/"cache"),compactEvidence=False,uroPin=self.sha,
                              clockSha=self.owner.plan.transfer(folder,req) if defer and self.owner.plan else None,
                              keyHint=self.owner.key_hint,retainNative=self.owner.share,
                              faultOrdinal=self.owner.fault)))
        self._proc = subprocess.Popen(["node",plugin/"mcp_stdio.js",config,self.root],
                        cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self._rpc("initialize", capabilities={},protocolVersion="2025-11-25",
                  clientInfo=dict(name="qcsf5-observation-host",version="1"))
        block, = self._tool("video_open", path=str(self.path))
        if defer:
            (folder/"exact-clock.json").unlink(missing_ok=True)
            data = json.loads(block["text"])
            require(data["clock_only"] and data["sha"]==self.sha and data["frames"]>0, "missing clock")
            self.time_base, self.shape = data["base"], tuple(data["shape"])
            self.clock_only = True
            self._stats["clock_opens"] = 1
        self._tool("observation_goal",goal="Retrieve requested original frames for independent review")
        self._validate(req)
        require(self.authorized(req), "access revoked")
        self._stats["opens"] += 1
        self._stats["initial_open_ns"] += perf_counter_ns() - start

    def _tool(self, name, **arguments):
        result = super()._tool(name, **arguments)
        if name == "claim_verify":
            self._proof = json.loads(result[0]["text"])
        return result

    def verify(self, req, candidate):
        with self._lock:
            self.direct = True
            try:
                # The original Q5/Q6 verifier owns the two separate MCP tool calls.
                receipt, = super().verify(req, candidate)
            finally:
                self.direct = False
            ref = receipt["reference"]
            folder = Path(self._folder.name)/"cache"
            journal, = (folder/"active-journal-v3").glob("*.jsonl")
            rows = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
            delivery = next(r for r in reversed(rows) if r["event"]=="delivery_request")
            goal = next(r for r in reversed(rows) if r["event"]=="goal")
            f, = delivery["frames"]
            item, = self._proof["items"]
            require(delivery["task_id"]==goal["task_id"] and delivery["video_sha256"]==goal["video_sha256"]==self.sha
                    and ref==f["evidence_id"]==item["evidence_id"] and item["integrity"]=="verified"
                    and (f["source_frame"],f["pts"],f["time_base"])==(receipt["ordinal"],receipt["pts"],self.time_base)
                    and f["png_sha256"]==item["original_sha256"]==item["redecoded_sha256"]
                    and sha256(self._images[ref]).hexdigest()==f["attachment_sha256"], "unbound image")
            require(self.authorized(req), "revoked after verification")
            self.attest.append({k:f[k] for k in ("source_frame","pts","time_base","png_sha256","attachment_sha256","in_catalog")}
                               | {"rgb":receipt["sha256_rgb"]})
            return [receipt]

    def __exit__(self,*args):
        try:
            if self._folder:
                f = Path(self._folder.name)/"plugin/spawns"
                events = f.read_text().splitlines() if f.exists() else []
                d = f.parent / "decode.jsonl"
                records=[json.loads(line) for line in d.read_text().splitlines()] if d.exists() else []
                self._stats.update(index_starts=events.count("index"), starts=events, decoded=records)
        finally:
            super().__exit__(*args)


class LazyCheckpoint(Checkpoint):
    """Use exactly as Q6; only the private origin of Checkpoint.run's LiveMCP changes."""
    def __init__(self,*args,lazy=True, addresses=None, share=False, cap=32<<20,
                 key_hint=False, fault=None, **kw):
        super().__init__(*args,**kw)
        self.lazy, self.share, self.fault, self.key_hint = lazy, share, fault, key_hint
        require(not (share or addresses is not None) or
                (self.grant["scope"]=="whole:stream0:v1" and (not share or self.options["reuse"])),
                "complete clock requires whole-stream grant and enabled reuse for sharing")
        self.plan = None
        if addresses is not None:
            require("grid" in self.selected and "grid" not in self.replacements
                    and not self.parallel_safe, "explicit plan requires a serial registered grid")
            self.plan = Plan(self,addresses,cap)
            self.replacements["grid"] = (self.plan,dict(samples=0,features=0),
                            "Predeclared source ordinals via full original PTS clock; not evidence")

    def __enter__(self):
        super().__enter__()
        try:
            if self.live:
                self.live = self.stack.enter_context(Demand(self,self.lazy))
                if "overview" not in self.replacements:
                    self.ops["overview"] = self.live.overview
                # navigation bound by Q6 to self.live at request time.
            return self
        except BaseException:
            self.stack.close()
            raise
