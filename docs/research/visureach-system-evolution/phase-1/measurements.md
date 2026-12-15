# 从视频到 Claim 的工程计时与验证

**测量结论**　在固定的 23 次工具调用中，调用独立 Python 证据进程的 8 个请求占累计工具往返时间的 **57.74%**。冷开占 **24.96%**。二者涵盖实际的测量工作、I/O、启动和返回开销。只消除进程启动或只优化前景，都无法收回整个区间。五轮中每轮的 10 次原图交付对应 7 个唯一原图 ID，另有 1 张裁图。重复交付是有意安排的对照。

这里衡量默认离线工具和合成素材的行为。没有模型思考、真实观察策略、付费调用或线上负载，也没有复跑正式基准。本文的 [产品基线](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41) 对应 [总图与模块表](README.md)，同任务其他样本独立列在 [JS 宿主验证](agent.md)、[检索验证](retrieval.md)、[算法剖析](https://github.com/AporiFell/EvidenWeft/blob/130cc68fc23d750a9fbc909ea5e81b8a558f9c41/docs/research/visureach-system-evolution/phase-1/algorithm.md)。

## 1. 输入与复核方法

Linux x86-64，容器 CPU 配额 4 核、内存限制 16 GiB。Node 24.22.3，Python 3.12.14，NumPy 2.5.5，Pillow 13.0.0，opencv-python-headless 5.0.0.93，FFmpeg 和 ffprobe 7.1.5，Tesseract 5.5.0。设置 `PYTHONHASHSEED=0`。工作区存在并行研究任务，未清空操作系统页缓存或固定 CPU 频率。冷、热只指产品缓存。

在仓库外空目录生成测试片。具体编码器构建可能影响文件哈希，换源须单列结果。两个文件均无私人内容。

```sh
ffmpeg -v error -f lavfi -i testsrc2=size=640x360:rate=12:duration=6 -c:v libx264 -threads 1 -preset fast -crf 18 -pix_fmt yuv420p fixture.mp4
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=3:duration=32 -c:v libx264 -threads 1 -preset fast -crf 18 -pix_fmt yuv420p tail.mp4
```

| 文件 | SHA-256 | 源帧 / 池 / 目录 | 用途 |
|---|---|---|---|
| fixture.mp4 | `de007f0f290c84a4e86c57e5483e00f6c98bca7df9e17af0609929678b1cdbe2` | 72 / 31 / 21 | 主计时、独立逐帧核对、算法仓适配 |
| tail.mp4 | `73e21c212d7df7b03ad31379aeb224a3649e8282a3654b1eaf91d821aded762d` | 96 / 96 / 33 | 30 秒窗、恢复、长片尾部 seek |

用 `node video_observer_offline060/mcp_stdio.js "$config" "$inputDir"` 启动。每轮新进程、新空目录。JSON 仅配置 `pythonPath`、`ffmpegPath` 和 `cacheDir`，输入目录仅含合成素材。先执行 `initialize` 和 `tools/list`。后续每行一条 JSON-RPC 2.0 `tools/call`，`params.name` 和 `params.arguments` 取下表。串行发起，按响应 ID 配对，检查无工具错误。每次从写入已序列化的请求前至读完完整响应行，用客户端 `time.perf_counter` 计时。包含 MCP 渲染和 Base64 输出，排除客户端响应 JSON 解析、图片核对、两次握手与进程启动。**计入**工具启动的 FFmpeg、Python 和子任务等待。不要再叠加内部计时。

## 2. 同一序列五轮

五次各轮 23 次往返之和依序为 **8,852.493 / 7,715.769 / 6,457.613 / 6,419.322 / 6,655.365 ms**。中位数 **6,655.365 ms**。表中份额用各行五轮之和除以全部 **36,100.562 ms**，四舍五入。行中位数不可相加推导一次完整观察。

| 步 | 实际工具与关键参数 | 最小 / 中位 / 最大值（ms） | 份额 | 关键输出 |
|---:|---|---:|---:|---|
| 1 | video_open，fixture | 1445.3 / 1784.9 / 2195.0 | 24.96% | 新索引 |
| 2 | video_open，同源 | 12.1 / 14.4 / 15.6 | 0.19% | 命中，重绑 |
| 3 | observation_goal，核查原始尺寸及采样覆盖 | 3.5 / 4.3 / 6.8 | 0.06% | 新任务 |
| 4 | catalog_search，earliest | 1.9 / 2.2 / 2.6 | 0.03% | 池共 31 |
| 5 | wave_query，默认 | 4.4 / 5.1 / 6.3 | 0.07% | 30 个提示 |
| 6 | evidence_search，默认 | 9.9 / 12.1 / 20.6 | 0.18% | 21 帧 |
| 7 | evidence_graph，第 6 步第二帧的 frame_id | 5.4 / 6.4 / 9.8 | 0.10% | 5 条边 |
| 8 | relation_figure2，PTS 10240 | 400.1 / 481.4 / 511.2 | 6.39% | 6 节点、3 对 |
| 9 | semantic_search，test pattern | 5.0 / 5.9 / 11.6 | 0.10% | dependency_missing，未执行推理 |
| 10 | delivery_request，PTS [0,3072,1024] | 469.9 / 553.1 / 764.0 | 7.83% | 冷读 3 张 |
| 11 | delivery_request，完全重复 10 | 10.6 / 11.8 / 24.0 | 0.21% | 热读 3 张，ID 及附件哈希不变 |
| 12 | source_resample，2–2.75 秒，count 4 | 145.1 / 155.2 / 187.3 | 2.21% | 4 张 |
| 13 | visual_compare，PTS 0→3072 | 374.7 / 469.0 / 568.8 | 6.37% | 成对测量 |
| 14 | compare_object_views，0 为原型、3072 为样本，同框 | 372.9 / 405.3 / 642.4 | 6.51% | 1 组比较 |
| 15 | relation_figure2，增量目标 1024，上下文 [0,3072]，同框 | 460.7 / 477.9 / 639.6 | 7.21% | 2 节点、0 对 |
| 16 | appearance_search，锚 0，0–2 秒 | 444.2 / 475.7 / 658.4 | 7.21% | 7 次比较、6 项匹配 |
| 17 | change_triggers，0–2 秒 | 524.6 / 555.1 / 1012.0 | 9.30% | 14 个候选 |
| 18 | change_recheck，上一步引用及首个触发 ID，0–1 秒，3 fps | 586.1 / 627.0 / 815.3 | 9.53% | 重查完成 |
| 19 | evidence_crop，首个原图 ID，同框，scale 1 | 321.4 / 368.7 / 461.7 | 5.22% | 1 张 260×180 裁图 |
| 20 | observation_record，create，direct，visual，引用 10 的三个原图 ID | 9.7 / 11.5 / 39.2 | 0.23% | 尺寸观察及 revision_id |
| 21 | claim_verify，传上一步 revision_id | 343.7 / 387.6 / 574.6 | 5.83% | 三张来源 verified，语义需复核 |
| 22 | observation_review，同版本 | 9.3 / 11.0 / 14.2 | 0.15% | 1 条 |
| 23 | observation_coverage，默认 | 5.2 / 5.9 / 15.1 | 0.11% | 31 扫描、21 提名、10 次原图交付 |

“同框”均为原生 `[30,30,260,180]`，第 15 步传 `incremental=true` 和单元素 `regions_native`。读图理由分别是核对三类采样状态的原始分辨率、亚秒间隔的时刻和测试区域几何。时基 1/12288。0、3072、1024 分别对应目录帧、已采样未提名帧、池外源帧。池外 PTS 用独立 ffprobe 源时钟确定。D1–D6 数量依次为 39、14、39、2、3、8，共 **105** 条提名。五轮 `catalog.json` 逐字节一致。

初次试跑中，“附件 SHA 必须等于原生 PNG SHA”的外部断言失败。查 [attachPng](../../../../video_observer_offline060/index.js#L466-L489) 可见传输保留结构与像素块，两个摘要代表不同字节串。五轮按两种身份分别核对。三张附件的 RGB 与原生 PNG 一致，哈希均与原生 PNG 有别，`claim_verify` 的三份独立重解哈希等于原生文件摘要。每轮 9 份缓存原图均逐一对照 FFmpeg 完整顺序解码的 RGB，含未作为图片交付的计算输入。每轮两个活动账本副本逐字节一致，26 个事件，10 次交付、7 个不同原图 ID。不能从 26 个事件反推 23 个工具调用。首轮检查失败未列入计时样本。

## 3. 进程内外分别看

分别以同一解释器从插件目录运行 `python -B -X utf8 python/evidence.py` 加下列参数。每种 7 次，按三种命令轮换起点，均新进程。外层计时含启动到退出。图请求 JSON 指向第一轮的 catalog、analysis，`action=figure2`、`pts=10240`。帧对请求用同轮原生帧 0 和 3 的路径及固定合成根 `p1`。

| CLI | 最小 / 中位 / 最大值（ms） | 能说明什么 |
|---|---:|---|
| `--help` | 238.8 / 268.6 / 369.4 | 仅有解释器、模块顶层导入、参数处理及帮助输出，无实际帧测量 |
| `research graph.json` | 383.3 / 445.6 / 502.5 | 3 对关系，与工具一致 |
| `pair pair.json` | 328.0 / 372.0 / 438.0 | 返回 channels，未计 JS 解析、保存及账本 |

另以 `python -B -X utf8 -m cProfile -o "$stats"` 逐一执行同一脚本和参数，各 1 次。图调用从进程外看 475.91 ms，profile 内 394.00 ms，`main` 内 128.06 ms，`node_bundle` 73.56 ms，图边生成 `figure2` 0.19 ms。帧对相应为 432.39、350.02、85.91 ms，其中两次 SIFT 共 23.27 ms。大量时间发生在进入业务函数前后。`--help` 的耗时不能直接当作可省的启动成本，profile 也有额外开销。

冷索引另跑一次 `python/index_video.py --video "$fixture" --out "$fresh" --keep-analysis` 的相同 cProfile 入口。外层 1789.81 ms，profile 内 1702.79 ms，`main` 1368.72 ms。下表使用累计时间，父行包含子行。FFmpeg 在管道中与 Python 交叠，不能把剩余差额标成解码时间。

| 边界 | 次数 | 累计 ms |
|---|---:|---:|
| resumable.scan / describe | 1 / 1 | 1309.91 / 290.40 |
| PIL.Image.save / sequence | 31 / 1 | 164.93 / 45.07 |
| nominate / foreground | 1 / 1 | 658.46 / 585.48 |
| register / charts | 228 / 1 | 166.00 / 56.01 |
| phaseCorrelate / warpAffine | 258 / 248 | 175.30 / 32.49 |
| NumPy median / pair_observations | 15 / 1 | 237.53 / 14.65 |
| merge / build_catalog / navigation.build | 1 / 1 / 1 | 0.49 / 46.99 / 1.05 |

在三个独立进程中再用 `runpy.run_path` 执行索引、图、帧对，按模块文件路径核对 `sys.modules`。索引导入产品自带的 `if16_research.nominate/select`、`if17_research.catalog` 和 `p1` 等。图额外走 `research_bridge` 及本地 p217、p223 运行时。图和帧对的业务分支不同。模块被加载只能证明导入，计算次数以 profiler 或调用计数为准。

## 4. 跨仓、恢复与其他工具

- **跨仓真实入口。** 用 [inventory.py](https://github.com/AporiFell/EvidenWeft/blob/f3330a0a586adc794bc44794d8196b33f7d929e9/benchmark/inventory.py#L64-L107) 扫描这两段视频，临时 `regression` 列表只含名为 synth 的 fixture，无标注。将产出的 manifest.local.json 与 regression.json 传 [run.py](https://github.com/AporiFell/EvidenWeft/blob/f3330a0a586adc794bc44794d8196b33f7d929e9/benchmark/run.py#L97-L174)，runtime 指向当前插件，`--modules nomination originals score`。默认身份检查按预期拒绝非冻结运行时。保持锁文件不动，另以明确的 `--candidate` 和独立目录验证当前产品。首次和同配置复用均完成，重新核验所有记录的产物摘要。与 MCP 首轮的 catalog、index、wave 三文件逐字节相同。可评分角色及关系均为零，未标注为 unknown，不能算作成功率。
- **维度隔离。** 六个新目录分别加 `--disable D1` 至 `D6`，每次完整提名多重集恰好去掉对应项，余项一致。六次和全量建库均为 228 次 register、30 次相邻 pair_metrics。原图数量全量 21，逐项关闭后依次 21、21、21、20、21、16。最后一项 D6 关闭时取到第 71 个栅格后 [originals](https://github.com/AporiFell/EvidenWeft/blob/f3330a0a586adc794bc44794d8196b33f7d929e9/benchmark/run.py#L31-L65) 关闭管道，FFmpeg stderr 有 Broken pipe，包装命令仍报 complete。独立完整解出 72 帧且进程正常退出后，再核验 7 组全部 141 份收据的帧号、PTS、RGB 摘要和落盘 PNG 像素，均吻合。该告警要保留，不能仅看 complete 推断子进程正常退出。Linux 上该脚本不测峰值工作集。
- **断点与精确定位。** 用第二个视频，默认 5 fps、30 秒窗，`--keep-analysis --interrupt-after-windows 1` 写入当前 JS 键对应的临时 checkpoint 目录。按设计在首窗持久化后中断。再经 MCP `video_open` 复用 1/2 窗。与新目录一次完整建库比较，两个窗口 JSON、catalog、index、wave 字节相同，池结构和 33 张分析图相同。新建目标后 `source_resample` 取 30–31 秒 count 4，账本确有 `verified_seek`，四个 ID 通过独立重解校验。未覆盖所有容器、VFR 或实际长片性能。
- **其余工具。** 另将 fixture 视频流复制进 MKV，混入 16 kHz 单声道静音和一条 0.5–1 秒文本为 SYNTHETIC CLOCK 的 SRT。真实 stdio 调用 `observer_guide`、`evidence_list`、`change_search`、`frame_ocr`、`video_text_search`、`evidence_detail`、`evidence_reference`、`external_source`、`object_candidate`、`state_chain`、`observation_dispute`、`evidence_routes`。字幕及详情文字、时段、通道类型、修订后的旧状态复核标记和两版观察均核对成功。OCR 执行完成但不评测识别质量。静音存在音轨，未配置 Whisper，ASR 返回 dependency_missing。离线两组工具名并集与默认 `tools/list` 的 **32/32** 一致，只代表入口触达。未配置 CLIP，另有 [语义预处理及流式 MCP 验证](retrieval.md)。
