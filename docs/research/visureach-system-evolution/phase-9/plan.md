# CDE-01 · 第九阶段实验约定

研究分支从 [2581e2f](https://github.com/AporiFell/dsh-visureach/commit/2581e2f1113c8af34707a515f1bab3d68b28d15b) 开始，启动时工作树干净、远端相同。通读并核对[第八阶段](../phase-8/results.md)十份交接材料。保留第七阶段 HOLD 与第八阶段 MEASUREMENT INADEQUATE。按本轮授权优先去掉整个重复分支，不重做 H1 校准、历史矩阵、正式影子或观察。所有生成片都归开发集，暴露、诊断、失败不得作为独立留出。

## 版本与约束

- 主分母是 [npm/visureach 的 rc.5 源码](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060)，使用静态工具发现的 Linux stdio，绑定 EW 323df669bb806984e18c25b3a75756504d646491 和 PL 9e212088c930bce2e02d24ef74dbc337ab0a0726。冻结实际入口和依赖，原臂使用干净源码。新臂只改临时副本。不能外推到已发布包或真实 DSH。
- [当前 main 7d2e02b](https://github.com/AporiFell/dsh-visureach/tree/7d2e02b776e4c898e7ee91662dc7d6d541573d64) 标称 0.6.1，插件相对 b961c69 无差异。与 npm 源分线。私人 0.6.0 的 88d7bfe、459ac68 只引用[旧结果](../phase-8/measurement-audit.md)。不混入兼容工作、集成候选或其他分支。
- 复核 [MIE-01](https://github.com/AporiFell/dsh-visureach/tree/e59df2223379ff97d50c95c3d04b4b2c35832e95/docs/research/mie-01/a0-a1) 和[最新复审稿](https://github.com/AporiFell/dsh-visureach/tree/e59df2223379ff97d50c95c3d04b4b2c35832e95/docs/research/visureach-system-evolution/review-2026-12-14)。A0 LIMITED PASS，A1 BLOCKED，联合签认 0/5，仍 REQUEST_CHANGES。A 的根与有序父链、B 的流段原点与未知时长按研究夹具核验。C 撤权与最后交付、D 计量清退、E 独立取消及恢复仍待宿主签认。不得改 phase2.v1，不做共享缓存或服务。

## 先验预算及执行次序

1. [依赖表](computation-dag.md)先区分版本、调用和必要复核。P0 字幕成本随 n 线性增长，历史 H2 后六次整个查询上限约 3.2 s，优先级最高。另一 P0 是非按需模式的第二次时钟探测，旧短片探针约 179 ms，默认按需的新增收益上限为零。P1 是长片多次前缀解码，历史 H5 两段各约 4.46 s，只能去掉重叠遍历，仍需两份独立来源读取。跨模块特征排后，已有请求内去重且邻域变化有反例。各段按关键路径并集，禁止相加作总收益。
2. A 用经典与完整模式对比原逻辑和内存传递，在默认按需上查重。短长、VFR、非零起点、目录外、缺时长、多流、截断、预算和修订。完整性由可信生成端与成功全枚举约束。B 测同任务同源 1、2、4、8、16 查询前缀，保留首轨、自动回退、窗口和页。比较逐次、只共用导出、共用条目。不同前缀相关，不充当独立样本。
3. C 比较原路径和有界批次，覆盖密集、分簇、稀疏和远距，核源独立。D 用现有前景和调度反例约束可共享边。最后走联合请求，调查本地获取与语音能力。无需服务或外站。
4. 固定调用、顺序、目标、原帧与停止点。新进程、新应用缓存，计入握手、发现、打开、调用和回传。先看操作数和逐输出等价，再看墙钟、CPU、内存及失败。单次规模曲线仅诊断，不以几十毫秒排序。任何削减观察、伪造未知或复核依赖交付对象均拒绝。只提交可审计汇总，原始输出和媒体仅在临时目录。
