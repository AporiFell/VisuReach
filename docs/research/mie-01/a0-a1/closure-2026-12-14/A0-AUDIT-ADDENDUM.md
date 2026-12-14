# A0 复核增补 · 2026-12-14 UTC

**保留限定 PASS。** 只接受 Linux 独立 MCP 与官方 DSH 临时自定义 profile 在锁定合成轨迹上重复交付一致这一历史结论。审计复算收据、重建原件与夹具，未再次运行插件、宿主、下载或整个 pilot。Windows、冷盘、桌面配置、动态撤销、推理、真实并发资源上限仍未知。原版 npm 0.7.0-rc.5 仍是唯一回退路径。保留[旧验收](../../A0-A1-ACCEPTANCE.md)原字节。[原状态](https://github.com/AporiFell/dsh-visureach/blob/fc5062704c1f13d3e6095ae4587e9b1046f5cec6/docs/research/mie-01/a0-a1/STATUS.json)的字段不变，当前入口仅追加本轮状态指针。

## 前序评估

1. 仍有效。起点 [fc50627](https://github.com/AporiFell/dsh-visureach/tree/fc5062704c1f13d3e6095ae4587e9b1046f5cec6/docs/research/mie-01/a0-a1) 与检查时专用分支一致。七阶段分支仍在 d4a7f080cabbc7ee1b6687ff57f3a5bbac9a3715，RFC 和路线末改为 f7767edebcecf1551f929c51dabb5e9d466e934b。没有新 MIE 放行。两宿主结果可复算，四层仍阻塞。
2. 需限定。60 是主试验服务启动行数。84 是经驱动断言的交付次数。18 对是同一进程内的双请求批次。以上均不能当独立媒体样本。旧表的进程 I/O 是关停前根 PID 快照。零读块不证明全树没有物理读取。
3. 新信息。四仓 FSE 均有第四阶段研究，明确了有限观察、读图与可回答性的区别。[签认仍缺](FSE-COORDINATION-ADDENDUM.md)。本次独立校验还发现 84 次交付只有 2 个轨道、3 个字幕、60 个原图引用摘要，不能拿引用摘要当作授权票或交付次数。
4. 执行调整。以原包字节、离线重建、两种 SRT 时钟与子进程校准填补可证实空白。把资源归因、独立抽样和可承受预算放在[另行确认](A1-COST-FEASIBILITY.md)之前。未进入候选阶段。

## 可复核事实

干净 detached 工作树检出上述完整 SHA，前后 git status --porcelain 为空。在 a0-a1 先执行以下两条，cmp 无差异，verify 通过 30 项摘要，三组批完成中位数为 400.89 / 305.70 / 56.7 ms。未出现历史检查失败。

```sh
set -eo pipefail
python3 -B summarize.py | cmp - receipts/summary.json
python3 -B verify.py
```

[原检查器](../verify.py)核清单长度和入口，没有独立读取 tar。新增 [audit.py](audit.py) 不导入旧统计器。仅在完整模式复用冻结生成器和 prepare，单独核 tar、公式、两种时标及派生源。[完整结果](audit.json)可按以下命令核验。S、PRODUCT_PY 和 EW 取[原说明](../README.md)的软件准备部分，S 只需两个 tgz、锁定 wheel 和 host 安装树。此处无需启动 README 后面的产品命令。

```sh
cd closure-2026-12-14
python3 -B verify_closure.py
python3 -B audit.py
python3 -B audit.py "$S" "$PRODUCT_PY" "$EW" | cmp - audit.json
python3 -B io_barrier.py
```

| 问题 | 复核结果与证据边界 |
|---|---|
| 归档 | 从留存 rc.5 及 rc.3 tgz 逐一重算 SHA-256、SHA-512 SRI、文件数和第一阶段部分文件锁。rc.5 全部 216 个唯一普通文件的字节摘要与[环境清单](../receipts/environment.json)相等，临时解包树也相等。未证明构建者身份或源码可重建发布包 |
| 环境与源 | 完整重建的 environment.json 对象逐字段相等。含工具二进制、Python、EW 四目录导出摘要、包锁、741 个非根锁位置中实际安装的 669 项版本摘要、wheel、包时标表。原留存第二安装的锁也逐字节相等。没有每个已装依赖文件、动态库、内核镜像的完整真实性证明。两版 FFV1 各 12 帧全解 RGB 逐像素相等，multi、missing 重新封装与两宿主收据一致。字幕起点细节见协调 B |
| 主试验 | [60 行](../receipts/pilot.jsonl)按六轮交替宿主，每宿主每轮 fresh、restart、revision、seed、update 各一次。12 个 rc.3 seed 无交付，48 个 rc.5 进程按 AABA、A、A、A 得每宿主 36 A + 6 B。退出均为 0，时间顺序成立，重用仅 restart。每格两种时延中位数和最大值均重算吻合。无逐进程 PID 或不可抵赖启动凭据。另有两宿主各 3 次控制和单独 1 次并发服务，均不在 60 内 |
| 交付 | [request 第 110–133 行](../../../../../research/mie-01/phase-06/run.py#L110-L133)在线核过文本、索引、RGB、引用 ID、类型及完整性标志。收据存源、原图 PTS、时基、偏移、摘要和长度。cue、rgb 是断言后的预期值，视频流 0 是驱动填入，单视频流探测支持该归属。两类交付 PNG 分别 43079 和 43854 B。84/84 字段自洽。无原响应、原 PNG、原引用内容或账本可再次验证，不能声称已从归档独立重放 84 次交付或证明每次权限 |
| 取消 | [驱动](../pairs.mjs)与[结果](../receipts/pairs.json)中每轮 0/1/2 个取消各一批，6 轮共 36 个结果。18 issued 有首证据，18 cancelled 无首证据。后者要求收到错误、signal.aborted、无 image 和文字中的指定 result_ref 标记。没有保存错误码、真实 abort 时点、原始结果或后台状态。不能排除别的错误与信号重合，不能证明任务终止、共享等待、释放或撤销时序。50 ms 是设定值 |
| 排除 | [排除说明](../setup/README.md)中的重封装时长失配没有计时行，未独立还原该失败。[试跑](../setup/excluded.jsonl)10 行中 DSH seed 断言失败，随后 update 无有效种子。整组与主批没有相同整行、process_ns、cpu_us 或请求完成纳秒。留存 smoke2、pilot、check1 和 pairs 文件与对应归档 cmp 相同。旧统计只读主批。没有全局运行标识，无法证明场外从未发生其他试跑 |

主批对应 [69be23c](https://github.com/AporiFell/dsh-visureach/tree/69be23c3d1a44468112354e851845c45ab2c9093/docs/research/mie-01/a0-a1)，[补充](https://github.com/AporiFell/dsh-visureach/commit/8a24d987c91c77322d7d75799b3ce626bf972361)扩展 host.mjs 的 owner/signal 和双请求入口。DSH 版本由驱动按安装锁填入，MCP 版本由服务返回。受控 DSH 使用本地元数据路由与真实工具执行器，无法外推至用户会话。默认 auto 未中与空窗的区别、同址换源结论只沿用已核对的[控制](../checks.py)及其保存字段。

## 资源口径修正

- [server 127–166](../baseline.py#L127-L166)配合[Meter 38–76](../../../../../research/mie-01/phase-06/run.py#L38-L76)。CPU 是收集器 RUSAGE_CHILDREN 在启动前与 wait 后之差，含已沿等待链回收的后代及关停，排除驱动自身。并行无关子进程会污染，脱离等待链会遗漏。RSS 约每 5 ms 遍历活树相加，且在关停前停止。采样有遍历开销、瞬峰遗漏和共享页重复。文件只在退出后对两个指定目录常规文件计 st_blocks × 512，非全工作区峰值，未扣硬链接重复或计目录、删除仍打开及清理。
- proc_io 单次读取**根线程组**的 [Linux /proc/pid/io](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html)。包含此前已 wait 汇入的后代，可遗漏活子进程、已退出未回收者及快照之后的工作。read_chars/write_chars 含管道等逻辑传输。read_bytes/write_bytes 是内核存储归因，不能直接当设备流量。60 行均有 read_bytes=inblock=0，write_bytes=512×oublock。两个边界碰巧一致，不能据此推断冷盘、页命中率或完整树全程读写。
- [独立校准](io_barrier.py)由外部观察者在屏障采样，受控孙进程写、fsync 并读回 1 MiB。三轮[原始记录](io-barrier.json)均见子进程 rchar=1048576、wchar=1048584（含 8 B 通知），read_bytes=0、write_bytes=1048576。根在子存活与 WNOWAIT 已退出时均未含载荷。回收后根相对未回收时增加 1048578 / 1048585 字符，扣根各 1 B 和子最后 1 B 读握手恰好等于活子快照，写块也汇入。不可再次加上子计数。初次读取僵尸自身 io 被内核拒绝，改用活子末端屏障及根 WNOWAIT。试用启动零点还多计根的 287 B 读取，故以回收前后差分隔离，保留原始基线。重跑只要求断言成立。
- **建议的后续方法**。每独立试验用新委派 cgroup v2，先入组再启动整树，驱动与旁路校验器分组另计。记录启动、首证据、交付、撤销、关闭及全组空闲并完成写回时的 cpu.stat、io.stat 同设备层差分、memory.peak、OOM 事件和目录实占高水位。保留原 RSS 指标另报，memory.peak 包含其他内存，不得替代 RSS 门槛。逻辑 I/O 采用受控单根回收所有后代后最终屏障差分，或按唯一进程身份采集退出前自身增量并剔除已汇入量。记录未捕获退出、逃逸进程、晚写及设备栈，归因不闭合则未知。此处 cgroup 根不可写，未测独占组、异步写回或真实工具树，仅验证协作屏障。没有回填历史数值。
