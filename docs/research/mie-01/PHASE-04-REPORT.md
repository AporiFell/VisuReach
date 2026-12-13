# MIE-01 第四阶段 · 按证据需求获取媒体的成本与可靠性

**研究结论。** 在 9 个固定离线请求里，选轨并合并任务交付 91,458 B，发起 5 次。逐请求重取整容器交付 822,699 B，发起 9 次。四个实验臂均得到相同的 10 条可回源记录。若整容器也允许合并，则只发起 2 次，代价是交付 182,822 B。**按需方案在这条轨迹上节省字节，但任务数取决于对照和同时需要的通道。** 不据此推断真实下载提速。

[Media Acquisition Planner RFC、意图和能力矩阵](PHASE-04-RFC.md) · [复现入口](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/README.md) · [固定判据](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/PLAN.md) · [主收据](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/trace.json) · [生命周期收据](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/lifecycle.json)

## 1　版本与实验边界

2026-12-13 UTC 核对 origin 为 AporiFell/dsh-visureach，分支 research/mie-01-media-intelligence。起始本地及远端均为 [04905ad7edf407b2c64b1f171c691affbf127de6](https://github.com/AporiFell/dsh-visureach/commit/04905ad7edf407b2c64b1f171c691affbf127de6)。按[原状态](https://github.com/AporiFell/dsh-visureach/blob/04905ad7edf407b2c64b1f171c691affbf127de6/docs/research/mie-01/RESEARCH_STATE.json) 复核第三阶段十项摘要。此前只验证了特定合成 PCM 分块与上下文，去掉上下文八组都有差异。本次不复用其时钟假设或推算 ASR 性能。

[当前审计基线 rc.5 的入口](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L974-L1029) 在 URL 下载后索引本地文件。[下载器](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/download.js#L12-L33) 每次建目录、请求视频和音频组合并可选择字幕。可重用本地路径。因此“每请求整件”只是反复按地址开片的概念对照，不能代表实际安装的流量。原始合成容器也不等同于站点返回的封装、质量或格式。

已读 Full-System Evolution [产品交接](https://github.com/AporiFell/dsh-visureach/blob/7468673ef2918035da267b49dafb1f1861ada493/docs/research/visureach-system-evolution/phase-2/handoff.md#L47-L84) 与 [EvidenWeft RFC](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md#L3-L35)。对方已验证本地正常下载与合成时标，本轮不重跑。无网络模拟服务、媒体下载、真实账号、模型、ASR、OCR 或产品执行。防御性静态建议和跨仓协调项列于本阶段 RFC。

## 2　离线小样及对照

[夹具](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/planner.py#L1-L43) 使用 Python 3.12.14 标准库按固定种子生成五个字节记录，记录头含流号、语言、时基、PTS、持续 tick 和长度。每条记录是自定义整容器的连续字节区间。合成载荷没有画面或发言含义。原件 91,411 B，SHA-256 `d3f11bf2a44f4830cc01daac65d2a49485d85186f47ca435d7db02a9e044857d`。目录紧凑 JSON 为 1,169 B，作为双方预置的可信参考，不计为请求流量。

| 全局流 | 类别 | 源 PTS / 持续 tick | 时基 | 精确半开区间，源秒 | 记录 B |
|---:|---|---|---|---|---:|
| 0 | 视频 | 450000 / 360000 | 1/90000 | [5, 9) | 65654 |
| 1 | 英语音轨 | 270000 / 144000 | 1/48000 | [45/8, 69/8) | 12405 |
| 2 | 中文音轨 | 278400 / 144000 | 1/48000 | [29/5, 44/5) | 12405 |
| 3 | 中文字幕 | 5375 / 2750 | 1/1000 | [43/8, 65/8) | 497 |
| 4 | 英文字幕 | 5500 / 2200 | 1/1000 | [11/2, 77/10) | 433 |

**回源检查。** [源映射](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/planner.py#L82-L116) 同时从原容器字节范围和单轨读取，验证整件、轨道、载荷摘要以及整数流号和 PTS。为每轨生成一个仅记录元数据的子视图，本地流号 0，局部起点 0，时基 1/720000。用有理数 `源秒 = 父轨起点 + 局部 tick × 子时基` 映回两端，要求精确恢复父轨 PTS 与持续时间。子视图不是新转码文件。另以手写的五对时间端点作独立检查。两条音轨等长但内容、源时间和索引不同，禁止仅按长度选轨。

[受控关系判据](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/study.py#L64-L83) 验证名义交叠只得 time_overlap_only，明示冲突保留 conflict，时钟未知或源不同保留 unresolved，恰好触边为 no_overlap。冲突标记由测试给定，无语义识别。真实独立站点表示若缺共同父源或分段时间证据，不得套用此仿射关系。

**固定轨迹。** A 会话首批同时订阅对白字幕、语音总结、画面事件、动作与对白联合、只查字幕和画面文字，目标语言中文。所有任务完成后，A 再订阅对白字幕，B 独立订阅中文字幕和英语音轨。[四臂](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/study.py#L84-L116) 完全相同的目标流依次为 3、2、0、0+2、3、0、3、3、1。意图和读取内容分开，联合请求有两个证据输入。各臂独立暂存。依次将每个在途任务推进至多 4096 B，再进入下一轮。

## 3　实测与反例

| 离线轨迹 | 逻辑交付 B | 发起 | 在途合并 | 成品命中 | 票据 | 临时件峰值 B | 总预留峰值 B |
|---|---:|---:|---:|---:|---:|---:|---:|
| 整件逐次取 | 822699 | 9 | 0 | 0 | 9 | 541971 | 822699 |
| 整件同会话合并 | 182822 | 2 | 6 | 1 | 9 | 91411 | 182822 |
| 按需逐次取 | 236165 | 10 | 0 | 0 | 10 | 196726 | 236165 |
| 按需同会话合并 | 91458 | 5 | 4 | 1 | 10 | 65654 | 91458 |

每票对应一个请求对一个对象的订阅，票数等于发起、在途合并与成品命中之和。主轨迹无重试。逻辑交付按实际追加的字节计算，临时件峰值为每次追加后、提交前同时存在的 .part 文件逻辑长度之和。总预留包括已发布件与任务声明长度，每臂成品留至结束。提供器内存、目录取得、摘要回读、文件系统块、协议、网络和实际时延均不在分母。完整性检查会重复读取合成对象，不能拿这些数字推算真实 I/O 或峰值 RSS。

- **预先判据通过。** 相对逐请求整件，候选交付量下降 88.88%，发起从 9 次降至 5 次。四臂按请求回源集合 SHA-256 同为 `95ef3bf0c1f0e69be6afcea17857f19fb149c0b4ce60f360debd680bcd07570d`。核验只去掉策略专属票号，保留请求和证据输入。
- **分离效果。** 仅选轨时字节下降 71.29%，发起却从 9 增至 10。再加入同会话合并，按需臂交付量再降 61.27%。面对同样能合并的整件，候选少交付 49.97%，多发起 3 次。不能声称在所有指标上支配整件。
- **单个联合请求反例。** 整件 91,411 B 一次，V+A 为 78,059 B 两次，节省 13,352 B。若每个额外任务引入超过 13,352 B 等价资源开销，按此单一成本模型就不划算。这个临界值是估算，没有外网实测。真实选择还要考虑授权、时限、共享前景和证据覆盖。

## 4　可靠性与失败结果

[任务管理器](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/store.py) 与 [13 个生命周期用例](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/lifecycle.py) 全部通过。状态桩表明进入预期分支，不能代替外部服务或操作系统故障验证。

| 场景 | 本地观测 |
|---|---|
| 同键并发、隔离 | 8 个线程在屏障后申请同一对象，进程内 RLock 下只发起 1 次，7 次合并，8 个独立票号。变更会话或策略创建不同任务。同会话已发布可命中 |
| 部分取消和最后取消 | 写入 4096 B 后撤销一人，另一人仍取得完整 65654 B，撤销票无结果。撤销最后一人则清空临时件，后继调度不发布。重复取消无额外作用 |
| 超时和重试耗尽 | 两步预算内写入 4096 B 并中断，下一步 timeout，未产生成功票。连续中断最多 2 次重试，共 3 次尝试后 retry_exhausted |
| 正常续传、源修订变化、前缀丢失 | 从 4096 B 断点复核修订、对象散列及前缀后续传，共写 65654 B。变更修订或检查点只剩 2048 B 均停止，已写量各 4096 B，清理且不发布 |
| 完整性与提交 | 真正比对长度和 SHA-256 后 fsync 同目录文件，os.replace 发布。最后写入前只有临时件，提交后 inode 相同，内容复核通过。额外校验失败由状态桩注入，497 B 未发布。未做故障攻击或断电测试 |
| 容量和降级 | 65654 B 上限下，预留不足拒绝，撤销后可接纳 12405 B 的音频，成品计入占用。只支持整件时未同意则零任务，明确允许后只发起 1 次整件 |

另有 [11 项规划检查和 6 种字幕状态](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/study.py#L35-L63)。能力未知、只能取整件、缺字幕、标签不符、未查及失败均保持不同原因。测试显式改选、联合获取和仅语音。用内存条目区分未查、失败、查空、空白、未命中和命中。没有从合成载荷推断文字。

## 5　复核与停止点

在 [固定研究目录](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/README.md) 运行 `python3 -B study.py` 和 `python3 -B lifecycle.py`，将 stdout 写到新临时文件并分别与 trace.json、lifecycle.json 用 cmp 比较，再运行 `python3 -B verify.py`。两组收据均重复生成并逐字节一致。[独立检查器](https://github.com/AporiFell/dsh-visureach/blob/cf485bef4aa3dda94aaa70162837e0619c9f857c/research/mie-01/phase-04/verify.py) 复算任务和字节、票据归属、所有原容器切片、时间两端与失败票无摘要。收据及程序摘要见[研究状态](RESEARCH_STATE.json)。

本轮使用真实本地文件操作和受控调度步。没有测量实际网络、不同站点能力、重定向、真实断网续传、进程间竞争、动态权限撤销、Windows、长期崩溃恢复、宿主或模型。小样在进程内串行推进写入，锁也覆盖本地文件操作，无法证明并行吞吐。真实站点常常没有可信父摘要和精确字节映射，缺少这些条件时应降为未知。

仅完成第四阶段。与 Full-System Evolution 的 schema、资源归属、取消语义、策略和第五阶段键约束见 RFC 第 3–5 节。未批准实施，未启动第五阶段、正式 BM02 或 BM03/AKS。
