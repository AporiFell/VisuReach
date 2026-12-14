# B · 时间契约 v2 草案

2026-12-14。技术方向附条件接受。仅验证 [离线适配器](temporal.py)，未获宿主或 EW 接入签认。

[固定 EW clock](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/clock.py#L30-L84) 请求 v:0，未取得全局号，使用浮点秒，末帧时长缺失时取相邻秒差的中位数。[demand](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/demand.py#L92-L113) 使用闭端，None 代表全源。[研究 Scope](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/research/visureach-system-evolution/phase-4/evidence_state.py#L24-L35) 使用唯一递增半开时钟。直接传上端会改变证据集合。

- Point 为修订 SHA、全局流、连续段、零起源序号、整数 PTS 和正分数时基。时间身份采用 A 的规范编码。秒仅显示。原始持续 observed_ticks 缺失时为 null，observed_span 为 UNKNOWN。已知时只表示源帧显示区间，不能证明整个区间的事件。estimated_seconds 与 internal_end 仅供调度。观测点集、计算支撑、已读点集、未查及不可判分别记账。
- 局部锚是局部整数 tick 与源有理秒的配对，须先验证资源父、修订、流、段、映射版本与无漂移。源秒 = 源锚 + (局部 tick − 局部锚) × 局部时基。输出标源域，拒绝再次平移。无锚、未知漂移或多段不连续不能交给单段适配器。跨段重建另需逐段证明。字幕名义交叠才算同刻，仅扩展 guard 才接触时为 possible，不增加已查覆盖。
- 对完整时钟按有理半开窗选点。空集返回空调用表。非连续选点按源序号连续段拆分，每次只传实际首尾闭端。返回原序逐元素比对 Point 六项，任何丢失、额外点、重排或错源则整次拒绝。重复 PTS、回跳或不完整时钟须拒绝。禁止按名义帧率填洞，禁止把扩大支撑当作扩大交付。

[新执行 B1–B6](receipts/test_time.json)由 [脚本](test_time.py)生成两音频、两视频与字幕。ffprobe 确认 v:0 是 2，第二视频是 3。真实 EW 输出末端 8 秒，原始末帧持续缺失，证据保持未知。相对字幕 375–1125 ms 加一次 5000 ms 与保留时钟的 5375–6125 一致，原版在此没有重复偏移的实测错误。半开窗 [5500,6000) 只取 5500、5875。单取 5500 和 6000 时两次闭端调用，5875 仍未查。另生成 48 kHz WAV，使用明确标注的合成锚，未核实时拒绝。复用了 A0 的时点，未复用历史 B1 结果。

本次加载固定 clock.py 和 demand.py 的源文件，直接调用 probe_source 与 select_bounds，闭端返回点由夹具按 EW 时钟筛选。未测试整条 EW 分析、宿主交付、通用多段重建或 ASR 时钟。首次运行因测试助手未接收关键字参数在 B4 中止，改为透传后整组重跑。
