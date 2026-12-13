# A0/A1 · FSE 协调请求与边界

2026-12-13 UTC。研究基线 [d4a7f08](https://github.com/AporiFell/dsh-visureach/commit/d4a7f080cabbc7ee1b6687ff57f3a5bbac9a3715) 等于检查时的远端 MIE-01 分支头。RFC 和路线最后更新于 f7767ed，未见新版正式决定。独立分支 research/mie-01-a0-a1 从该点创建。

**五项均未找到明确共同签认。** 查阅产品与算法两仓远端分支、FSE handoff、RFC 和第三阶段依赖说明，GitHub 以 MIE-01、FSE 或 visureach-system-evolution 搜索两仓 issue 和 PR 未找到匹配签认。范围外的私下决定未知。此文是待回复的协调请求，未向外发送。请两仓维护者及宿主负责人逐项给出决定、适用提交、版本、责任人、验收夹具及可回查的批准记录。仅有原型测试通过不能解除阻塞。

- [产品第三阶段](https://github.com/AporiFell/dsh-visureach/blob/66f642e0ac4e58dcad72bc6c01e79e350db26748/docs/research/visureach-system-evolution/phase-3/handoff.md#L16-L35)较上一轮 7468673 增加有向帧对、受限窗口、有序发布及取消实验。插件仍对照 88d7bfe，串行受控快照与临时替换有明确局限，未批准接入 rc.5。小缓存也曾慢 8.60%。
- [算法第三阶段](https://github.com/AporiFell/EvidenWeft/blob/9054b699f0ad2650e94067e106ff9f67a3020b59/docs/research/visureach-system-evolution/phase-3/dependencies.md#L27-L38)较 9ee5cbd 增加邻域支撑和转换失效约束。变支撑的 16 行有 8 行变化。相同帧不能推出邻域分析可复用。
- 继续遵循[第二阶段证据限制](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md#L22-L35)、[调度说明](https://github.com/AporiFell/PrediLoom/blob/97d73c8d60bee039ae5c8aacf00e752a7e09d968/docs/research/visureach-system-evolution/phase-3/scheduling.md)和[留存边界](https://github.com/AporiFell/EvidenWeft-Archive/blob/e96cbd52a72df1a3174933bbb308db5cc225aea9/docs/research/visureach-system-evolution/phase-3/provenance.md)。不改变 Agent 请求顺序、自由回看、停止或证据范围。

| 未签认项 | 请求决定 | 回归依据 |
|---|---|---|
| 证据版本和多父适配 | 产品与算法确认冻结旧 schema，新计算父 DAG 与观察触发关系拆开，原图、交付附件及派生图分别绑定，交付票不得缓存 | 原样重放旧收据，拒绝孤父、跨源与循环，OCR 与原图只计一个根 |
| 时钟和映射 | 共同定义根流、整数 PTS、分数 time_base、连续段、半开边界、偏移及 guard。缺锚为 unknown，仅容差接触未决 | 非零起点、VFR、重号与间隙、双流、无时间和字幕末端。不可重复加偏移 |
| 宿主权限所有权 | DSH 与 MCP 各自拥有授权及订阅者，确定任务、通道、策略代次的来源和撤销线性化点。先阻止旧交付再清退 | 读前、提交前、交付前撤销与重新授权均不复活旧票 |
| 配额与生命周期 | 宿主确定会话上限、实占和预留、持有租约、过期与清理责任。保留期数值未定，不允许跨会话候选复用 | 超大件、满盘、全部持有、活动租约到期、清理后实占与孤件对账 |
| 取消与多进程恢复 | 共同指定订阅取消、代次、单写者、迟到拒收与崩溃恢复协议 | 部分和全部取消、有序发布、进程退出、同长损坏、恢复后重验，失败回到原包 |

本轮允许原版基线、独立夹具及设计。真实产品影子、公共接口和四层实现均保持关闭。不得将产品原有索引的重用计为候选命中。
