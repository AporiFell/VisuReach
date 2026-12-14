# FSE 跨仓协调增补 · 2026-12-14 UTC

**五项方案可送审，联合签认 0/5。A1 BLOCKED。** 下文区分现状、提案和待执行回归。没有联系维护者、提单或提交公共契约。签认检查结果 NOT FOUND 只涵盖可见材料，私下决定 UNKNOWN。评审须逐项返回有权限的签认人身份与职责、决定、适用宿主和提交、版本、回归结果及可核验记录。

## 证据快照

四仓用 git ls-remote --heads 检查 main 与 research/visureach-system-evolution。按[上次记录](../COORDINATION.md)的四个锚点逐仓比较至本表固定提交，产品与算法使用 git diff，另两仓用 GitHub compare。四处增量均限第四阶段研究。GitHub 各仓搜索 is:issue 与 is:pr，updated 降序、各取最多 100 条，返回 issue 均 0，PR 按表顺序 3、5、6、5 条，检查标题、正文及评论计数（均 0），最新更新 12 月 10 日。可见 PR 涉及文档、IC-01 或早期研究，没有可核验的本轮签认。未检查不可见的审查或私下通信。

| 代号与 main | FSE 第三阶段 → 第四阶段 | 影响 |
|---|---|---|
| V · dsh-visureach b961c696e121abcf7bd72f7f55fea20b4922d655 | [66f642e0ac4e58dcad72bc6c01e79e350db26748](https://github.com/AporiFell/dsh-visureach/blob/66f642e0ac4e58dcad72bc6c01e79e350db26748/docs/research/visureach-system-evolution/phase-3/handoff.md#L16-L35) → [0f7bcc76b103dc1061158ccfccd20e828da4c254](https://github.com/AporiFell/dsh-visureach/blob/0f7bcc76b103dc1061158ccfccd20e828da4c254/docs/research/visureach-system-evolution/phase-4/handoff.md#L37-L57) | 重叠窗的有序发布、取消和断点限研究。新策略 8/8 结论一致但只有 3/8 原图集合相同。MIE 不能以此减少观察。主线安装与 Python 发现改在 0.6.1，未取代 npm 基准 |
| W · EvidenWeft f3330a0a586adc794bc44794d8196b33f7d929e9 | [9054b699f0ad2650e94067e106ff9f67a3020b59](https://github.com/AporiFell/EvidenWeft/blob/9054b699f0ad2650e94067e106ff9f67a3020b59/docs/research/visureach-system-evolution/phase-3/dependencies.md#L27-L38) → [44bb951d51fbf0de272376a2d13255f0f52adc73](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/docs/research/visureach-system-evolution/phase-4/evidence.md#L15-L28) | 邻域、方向与计算支撑会失效。新对象要求可信上游、完整递增时钟，分别记录交付、可读、可回答。未提供授权服务 |
| P · PrediLoom 94847b1235caaeb28fa48026fdd9b9fa178d37fc | [97d73c8d60bee039ae5c8aacf00e752a7e09d968](https://github.com/AporiFell/PrediLoom/blob/97d73c8d60bee039ae5c8aacf00e752a7e09d968/docs/research/visureach-system-evolution/phase-3/scheduling.md#L17-L27) → [92ba4128f3ffb2a328408923cefff536b4d17df1](https://github.com/AporiFell/PrediLoom/blob/92ba4128f3ffb2a328408923cefff536b4d17df1/docs/research/visureach-system-evolution/phase-4/advisory.md#L22-L38) | 共享等待为设计。建议可绕过、回看和中断，未知与当前无需回答分开 |
| R · EvidenWeft-Archive e4cacc25cde6c054dc13502efc87228bc4dee6ef | [e96cbd52a72df1a3174933bbb308db5cc225aea9](https://github.com/AporiFell/EvidenWeft-Archive/blob/e96cbd52a72df1a3174933bbb308db5cc225aea9/docs/research/visureach-system-evolution/phase-3/provenance.md#L15-L22) → [b5062da5353084a6aa518ad736d2e37ffe4491e5](https://github.com/AporiFell/EvidenWeft-Archive/blob/b5062da5353084a6aa518ad736d2e37ffe4491e5/docs/research/visureach-system-evolution/phase-4/provenance.md#L3-L36) | 留存复算方法和汇总，局部原始轨迹不提交。归档规则没有规定宿主缓存 TTL |

版本 N 指[已验 tarball](A0-AUDIT-ADDENDUM.md) 0.7.0-rc.5，H 指[锁定 DSH](../host-lock/package-lock.json) 0.2.2-rc.5。以下 N 源码链接固定 npm/visureach 的 9b3a8d97fe67678a9011972bb0f298f8e5470bbf。index.js 与包内逐字节相符，另四个链接文件规范化换行后相符，不据此证明构建来源。EW 运行时在 integration/isi-01-02-candidate 的 323df669bb806984e18c25b3a75756504d646491。V 的产品对照仍为 88d7bfe，另有[独立源码路径](https://github.com/AporiFell/dsh-visureach/blob/0f7bcc76b103dc1061158ccfccd20e828da4c254/docs/research/visureach-system-evolution/phase-4/paths.md#L10-L13)。不得替换 N。

## 逐项决定请求

版本列引用上表两端及下文固定来源。状态针对本轮建议，签认栏针对已有授权。责任分工都是请求，未指定或假定任何人已担责。

| 项 | 待决定 | 状态 | 签认人 | 适用版本与依据 | 回归 | 未决阻塞 |
|---|---|---|---|---|---|---|
| A | 旧收据不变，增量图另版 | PROPOSED | NOT FOUND，无可识别签认人 | W、V、N、phase2.v1 | A1–A4 | EW 与产品未确认版本、适配损失与根计数 |
| B | 通过源点集合转换区间，每条坐标只变换一次 | PROPOSED | NOT FOUND，同上 | W、N、EW 323df66 | B1–B6 | 闭端转接、断段和歧义处置未签 |
| C | 宿主串行化撤销与最后交付 | PROPOSED | NOT FOUND，同上 | V、W、N、H | C1–C4 | 两宿主均缺签认的代次来源与最后可撤回边界 |
| D | 宿主按会话计费、持有、清退 | PROPOSED | NOT FOUND，同上 | R、V、N、H | D1–D5 | 上限、租期、保留期、异常清理归属未定 |
| E | 分订阅者取消，代次隔离单写与恢复 | PROPOSED | NOT FOUND，同上 | P、V、N、H | E1–E5 | 无共享等待、跨进程所有权转移与崩溃协议签认 |

## A　证据版本与最小夹具

[旧 RFC](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md#L18-L35)与[严格 schema](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/docs/research/visureach-system-evolution/phase-2/evidence.schema.json#L73-L120)不允许追加字段。仅 OCR 可有一个同帧原图父。旧 ID 的哈希含引用，不能作稳定计算地址。

提议研究旁表 mie.evidence.draft1。原包络、编码、ID 和校验器完整保留，适配记录旧版本、旧行摘要、可表达性与缺失原因。未知版本拒绝，不能无损表示时不降版。计算节点以域、源修订、表征、真实流与时钟、方法版本、配置、依赖范围、内容摘要和有序 (角色、父摘要) 列表决定身份。先验父存在与同域，再拓扑校验，拒绝孤父、自环、循环、跨源和静默合并。独立资源须先有核实的同根映射，否则分别存放。触发回查的线索只写尝试关系，允许重访，不参加计算拓扑。观察账另存未知、冲突、未读、失败、可读与结论。交付票绑定即时权限、代次、订阅者、请求槽及实发字节，逐次签发，旧票即使像素相同也不能缓存再交付。

- A1 以旧 visual F（A0 流 0、源帧 2、5500）及同帧 OCR O 构造合法旧行并按旧规则重算 ID。往返后旧校验器仍通过，O、裁图和 F 合计一个视觉根。第二次看同帧交付计数加一。
- A2 原生 PNG、附件 PNG 与派生裁图各有摘要、尺寸和变换。仅附件重编码且 RGB 一致时更换附件身份，原图不变。裁图即使像素相同也保留父和 ROI。
- A3 再取帧 6 构造有序双父对。反转顺序产生另一计算，不能投影为单父。分别移除一父、替换成标题修订版、加入反向边，均拒绝整项。
- A4 字幕提示去看 F，再用 F 要求复查字幕，计算父不变。冲突不覆盖，重复提示不增加独立根，旧订阅者的票不可取用。

## B　时间映射与回归

[运行时 demand](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/demand.py#L81-L113)用整数闭端，[研究 Scope](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/research/visureach-system-evolution/phase-4/evidence_state.py#L12-L35)用半开、唯一 PTS。两者不能直接传相同上端。[N 字幕导出](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/evidence.py#L180-L230)不带 -copyts，按容器起点加偏移。ASR 分支另按裁段起点，未推理。

提议每个连续段保存源摘要与修订、表征父、全局流号、段号、帧或包序号、有符号整数 PTS、正有理 time_base、持续 tick 或 unknown、坐标域、锚对、映射版本和 guard 来源。源秒为 PTS × time_base。局部秒按源锚 + (局部 tick − 局部锚) × 局部时基映射一次，保留变换历史。源域禁再加起始值。缺锚、未知漂移、断段无映射均保留原值及 unknown，不补零。请求、计算支撑、可读覆盖与交付分列。

| 回归 | 输入 → 预期 |
|---|---|
| B1 已测输入 | [复算](audit.json)两版相对 SRT 首句 [375,1125) ms + 5000 与保留源时钟 [5375,6125) 相等。已转源再加会得 [10375,11125)，与包 PTS 矛盾，拒绝。不能再加首包 5375。未发现此例原版重复加 |
| B2 | 1/1000 下查询 [5500,6000) 仅 5500、5875。向闭端传所选源点首尾并回验集合。空集不发整片请求，6000 不得算入。VFR 不插帧 |
| B3 | [6125,6375) 与前后字幕只触边，零命中。扩展 guard 才相碰只能 possible，不能确认为同刻，毫秒网格不代表作者同步误差 |
| B4 | 两帧同 PTS 不同序号或跨断段回跳。以段及序号区分，旧唯一时钟适配拒绝。缺时标、未知末帧持续、断点之间不外推覆盖 |
| B5 | 两音轨起点 5625、5250，独立资源 1/48000 的第 48000 tick 只有验证对应段的零点后才加一秒。不同流或相同数值不自动合并 |
| B6 | 仅交付 5500 和 6000，5875 未查。完整支撑窗也不能推断点间动作，重算时钟版本须使旧映射失效 |

## C　宿主权限与撤销顺序

[N 的 MCP](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js#L10-L75)有授权根、进程 Agent 和串行写出。[静态及动态注册](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/ic01_plugin.js#L68-L105)进入 offlineApply。[交付](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/index.js#L2062-L2103)核源、追加账本再返回。[H 驱动](../host.mjs#L28-L47)在工具完成后还读附件。锁定 @deepseek-ai/dsh-tools/lib/pipeline.js 第 465–487、512、547 行有信号检查，文件摘要见 audit.json。取消信号和工具可见性均不足以证明策略撤销。末次检查至实际交付还有异步窗口，无法排除旧交付逃逸，未实测发生过逃逸。

| 范围 | 已观察 | 待签责任 |
|---|---|---|
| 授权、通道与代次 | MCP 启动目录、下载开关。H 用临时 profile、Agent、注册表 | 各宿主提供可信会话、授权域、通道、策略代次与撤销来源。不由缓存或 EW 猜测 |
| 订阅与任务 | H 请求和 signal，N 绑定及目的、task_id。MCP 无等价并发取消接口 | 宿主发订阅与请求身份，协调者管理任务和运行代次。插件验证源及范围，EW 仅消费可信快照 |
| 最后交付 | MCP stdout，H 工具结果与附件可见性 | 宿主在最后不可撤回的队列提交或附件授权点仲裁，所有可读入口同序重验 |

提议在同一宿主串行域中提交撤销，原子提升策略代次、封旧票并禁止队列旧件提交，此刻为线性化点，之后才通知取消与清退。每次交付在同一域内比对当前代次、权限、修订、订阅者、通道、范围与引用并提交，中间不得异步脱锁。若排队仍可撤回，则在出队时复核。已不可撤回的字节仅能记录先行交付，禁止后续回读，不能许诺收回。无法给出顺序则阻塞。

回归用两订阅者与确定性屏障。C1 读前撤销，无读取。C2 计算后提交前撤销，无发布。C3 在附件待取、出队前分别撤销，旧票均不可见，逆序仅保留已先行交付。C4 重新授权同账号、换通道或修订，旧票仍拒绝，另一有效订阅独立判断。核对授权序号、撤销与不可撤回提交顺序和输出字节，不靠睡眠判定。

## D　资源与生命周期

提议每会话独立命名空间与资源账，宿主管理硬限 Q 和租约，写者上报分配及移交，唯一清理者负责孤件与重启对账。Q、租期、续期与保留期均 **null 待签**。只允许会话内，关闭即封禁旧访问，待持有结束再清理。Archive 留存研究摘要不意味着可保留候选对象。

实占 A 按唯一设备和 inode 计活动、暂存、索引、目录、隔离和已删除仍打开的分配，另列逻辑字节、共享块及无法归因量。预留 R 仅含未实际分配的承诺，写入后原子转账，不能双计。准入要求 A + R + 新增最坏分配 ≤ Q，并有文件系统可分配余量与内存预算。分配不可界定就旁路。删除后等句柄关闭并对账再减，跨会话禁止借用。

| 回归 | 预期 |
|---|---|
| D1 超大件或全部持有 | 旁路，不强驱逐，原版仍需授权 |
| D2 写中满盘 | 不发布半件，清暂存或转隔离，实占未消失前不释放额度 |
| D3 活动租约过期 | 禁新借用与旧写者发布，等待读者释放或证实失主，不能直接删除 |
| D4 同目录孤件、硬链接及删除未关闭 | 逐项核对 inode 和预留，未知归属隔离，重复清理不重复减账 |
| D5 关闭并新开会话 | 即使源摘要相同也不认旧候选、旧票或旧租约，清理责任可追踪 |

## E　取消与恢复

[N 现有 SQLite 锁](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/process_lock.js#L10-L36)保护指定操作。进程死亡释放锁，不保证外部文件与 JSONL 同事务。V 的单协调者与 P 的等待者设计没有证明双进程恢复。

提议状态为待准入 → 已预留 → 运行中 → 私有暂存 → 验证完成 → 单写提交 → 独立交付或拒绝 → 释放。分开记录策略代次、任务代次与所有者令牌。每一代最多一个提交者，提交时在同一互斥域内验证所有权、代次、输入、授权、有效订阅和完整性，同文件系统原子替换并同步目录。失主或末订阅退出先封代次，再终止并等待子树，未清退仍计费。迟到结果隔离。崩溃进入待对账，恢复必须重核所有权、修订、父链、摘要、时钟、授权和租约。新会话不恢复旧候选。不能证明一致则封存、记录失败并在授权允许时退回 N。

| 故障注入设计，均未运行 | 验收观察 |
|---|---|
| E1 同作业两订阅，首人退出 | 只拒其票，另一人收到完整结果，提交一次 |
| E2 最后一人退出，同时旧进程晚到 | 提升代次后零交付，停止、回收并对账，新订阅不复活旧代 |
| E3 两进程同目录争写，旧写者失租后恢复 | 强制后到先完成，最多一份可见且属有效代，失租者不得覆盖 |
| E4 分别在暂存、同步、改名、记账间终止 | 重启先隔离，任何半件、同长损坏或无父件零命中。无重复发布或扣账 |
| E5 子进程尚活时协调者退出，重启遇权限变更 | 确认子树停止及租约归属再清理，先拒旧票。无法确认则保持隔离并报告未决 |

评审夹具统一用 A0 合成源、标题修订和固定时钟，按编号一次只改变列明条件。保存预期与实际事件顺序、原始和交付摘要、根与父的对照、授权结果、实占与预留变化。任一错源、错轨、错时、误报覆盖、越权、错误交付或撤销后复用立即失败。此处仅为回归规格，未实现公共适配器或共享任务。
