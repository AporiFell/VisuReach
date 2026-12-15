# VisuReach 四仓交付索引

第七阶段交接 · 2026-12-14 UTC · 研究分支 `research/visureach-system-evolution`

**保留原审计包，暂不采用第六阶段候选。** 94 次合成运行通过功能检查，其中 92 次针对两个私有 Linux 安装包，2 次为 rc.5 源码对照。共核对 296 个原图交付槽。六组性能预算通过五组。空缓存字幕后单帧核源快 17.54%，扩至全部七帧快 10.78%。已知 PTS 冷直达慢 141.82 ms，超过预设 50 ms，单次 66 秒片全程也偏慢。没有据此推断真实 Agent 成本或归因于代码。没有部署或发布。

**快速入口**　[验收报告](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/results.md) · [输入与预算](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/plan.md) · [复跑](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/research/visureach-system-evolution/phase-7/README.md) · [回退和路线图](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/roadmap.md) · [按问题找证据](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-4/field-guide.md)

## 15 项交付

下表链接均锁定到提交。阶段一至六引用的是当时的研究结果，版本与边界沿用各报告。新增检查只覆盖本次列明的入口和素材。

| # | 交付与固定入口 | 已完成范围、决定及缺口 |
|---:|---|---|
| 1 | [系统架构审计](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/README.md) · [算法](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-1/algorithm.md) · [规划](https://github.com/AporiFell/PrediLoom/blob/d546ff0665a499ac289968a3404789f59278c46b/docs/research/visureach-system-evolution/phase-1/prediloom.md) · [归档](https://github.com/AporiFell/EvidenWeft-Archive/blob/d1557b145b6733a948fcd5f4703be2dd156f8973/docs/research/visureach-system-evolution/phase-1/archive.md) | 审计。产品携带算法副本。按实际源码、输入与入口区分独立规划研究和在线调用 |
| 2 | [跨模块计算 DAG](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/observation.svg) · [图源](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/observation.dot) · [查询依赖](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/retrieval.md) | 已绘制单轮计算依赖。按需分支及下一轮决策分开，不能把所有路径耗时相加 |
| 3 | [架构与数据流](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/README.md#L22-L116) · [证据账本](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/agent.md) · [多模态流](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-2/handoff.md) | 离线源、目录、原图、元数据、派生、修订和核验，另列 live 与评测边界。跨仓建议环见下图 |
| 4 | [基线实测](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/measurements.md) · [机会清单](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-1/opportunities.md) · [上限](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-3/budgets.md) · [本次成本](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/results.md#L47-L94) | 预算和实测已分开。字幕路径有收益，不能抵消直达失败或替代整机峰值 |
| 5 | [多模态证据 RFC](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-2/rfc.md) · [Schema](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-2/evidence.schema.json) · [核验器](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-2/check_receipts.py) | 研究契约可检查。产品公共契约未变。授权、时间、根和可判范围是前提 |
| 6 | [跨模态原型](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/research/visureach-system-evolution/phase-2/run.py) · [判断逻辑](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/research/visureach-system-evolution/phase-2/contract.py) · [结果](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-2/handoff.md) | 已做受限模板下的交叠、冲突和未知。不能据字幕、ASR 或 OCR 推断动作或落盘 |
| 7 | [时间邻域依赖](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-3/dependencies.md) · [失效实验](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/research/visureach-system-evolution/phase-3/test_neighborhood.py) · [结果](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-3/measurements.md) | 隔离验证。保留邻域及方向，边界仍需重算。未接入产品增量缓存 |
| 8 | [跨空间和跨维度方案](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-3/handoff.md) · [原型](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/research/visureach-system-evolution/phase-3/overlap.py) | 有向端点可共享同等计算。不同区域、栅格或权限不能沿用判定。小缓存有负收益 |
| 9 | [有界调度](https://github.com/AporiFell/PrediLoom/blob/d546ff0665a499ac289968a3404789f59278c46b/docs/research/visureach-system-evolution/phase-3/scheduling.md) · [双槽实验](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/research/visureach-system-evolution/phase-3/pipeline.py) · [成本](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-3/measurements.md) | 已试验。冷建库较快但 CPU 和内存上升，保留串行默认值 |
| 10 | [PL 的缺口建议](https://github.com/AporiFell/PrediLoom/blob/d546ff0665a499ac289968a3404789f59278c46b/docs/research/visureach-system-evolution/phase-4/advisory.md) · [EW 的状态](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/docs/research/visureach-system-evolution/phase-4/evidence.md) · [产品协同](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-4/handoff.md) | 可运行研究对象。判分时结合真实工具表和已核回执。未部署跨服务编排 |
| 11 | [Agent 执行计划](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-4/field-guide.md) · [入口差异](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-4/paths.md) · [开发回放](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-4/measurements.md) | 已有改进方案和受控回放。可拒绝建议、补查、重验或停止。真实 Agent 自主性未验 |
| 12 | [可靠性审计矩阵](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-5/matrix.md) · [版本边界](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-5/handoff.md) · [本次恢复与回滚](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/results.md) | 静读与良性实测分开。只验证本机两包的正常路径，正式渠道和故障恢复不外推 |
| 13 | [测试与命令](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/research/visureach-system-evolution/phase-7/README.md) · [结果](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/results.md) · [PL](https://github.com/AporiFell/PrediLoom/blob/d546ff0665a499ac289968a3404789f59278c46b/research/visureach-system-evolution/phase-7/test_advice.py) · [EW](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/research/visureach-system-evolution/phase-7/test_prefixes.py) · [Archive 复算](https://github.com/AporiFell/EvidenWeft-Archive/blob/d1557b145b6733a948fcd5f4703be2dd156f8973/docs/research/visureach-system-evolution/phase-7/check_costs.py) | 首次封存批已执行。功能通过，预算 HOLD。模板重跑属开发。媒体、键和原始轨迹不上传 |
| 14 | [唯一产品改进 459ac68](https://github.com/AporiFell/dsh-visureach/commit/459ac68276af6b6b4d2435c730c163340dcd6bb9) · [三方案选择](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-6/architecture.md) · [实施和既有测试](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-6/handoff.md) | 第六阶段按操作导入依赖已独立提交。第七阶段只交付文档与测试，无新生产改动、PR 或 Release |
| 15 | [回退和后续路线图](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/roadmap.md) · [深度 RFC](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-6/rfc.md) · [只读重放](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/research/visureach-system-evolution/phase-6/shadow.py) | 先查直达波动，再另行验证真实任务和部署。深度设计只验证了单写者内存原型，未实施服务迁移 |

## 一次观察如何衔接四仓

```mermaid
flowchart TD
  Q[问题、授权范围与可接受的停止条件] --> V[VisuReach 绑定源、时钟、目标与会话]
  V --> I[产品内置 EW 算法生成候选与测量]
  V --> X[首轨文本与其他可用线索]
  V --> F[按真实 PTS 直接读原图]
  I --> N[选择需要查看的范围]
  X --> N
  N --> F
  F --> L[原图收据、父链、账本与独立重解]
  L --> H[按引用复核，存在、首见和未知分别回答]
  L -.-> E[EW 研究状态，保留未见与不可判]
  X -.-> E
  E -.-> P[PL 研究建议，核对需求和现有工具]
  P -.-> D[调用者决定补查、换工具、挑战或结束]
  D -.-> N
  D -.-> H
  H -.-> A[Archive 仅本地复算获准统计]
```

实线为经典路径中的数据流和调用者选择，虚线为研究侧协作。提名与文字可以定位，只有实际交付、可归属、已核验的视觉根才能进入本次图像判断。首尾已查时，中段仍未知。原图与裁图只算一个根。验证摘要不判断语义。研究建议和 Archive 均不在经典安装包的必经调用链中。

## 版本与责任

| 原仓 | 进入第七阶段的固定头 | 本次复跑定位 |
|---|---|---|
| dsh-visureach | [b84b161](https://github.com/AporiFell/dsh-visureach/tree/b84b161dd1c86af999f07113496a25e23745b98a) | [最终封存](https://github.com/AporiFell/dsh-visureach/commit/ce6f97e79e0c055295ac3ee2d3e32b13fbda1b1f) · [采集与判分源码](https://github.com/AporiFell/dsh-visureach/tree/bc4787f9efe55d2b3160fc7fc5dc168dbe66b457/research/visureach-system-evolution/phase-7) · [交接](https://github.com/AporiFell/dsh-visureach/blob/622020f421a7f862b996e69ae7e6927bb1c04693/docs/research/visureach-system-evolution/phase-7/results.md) |
| PrediLoom | [92ba412](https://github.com/AporiFell/PrediLoom/tree/92ba4128f3ffb2a328408923cefff536b4d17df1) | [d546ff0 建议边界](https://github.com/AporiFell/PrediLoom/blob/d546ff0665a499ac289968a3404789f59278c46b/research/visureach-system-evolution/phase-7/test_advice.py) |
| EvidenWeft | [44bb951](https://github.com/AporiFell/EvidenWeft/tree/44bb951d51fbf0de272376a2d13255f0f52adc73) | [5382726 有限真值表](https://github.com/AporiFell/EvidenWeft/blob/5382726c00b4953c352e97ef44989b8cb136805a/research/visureach-system-evolution/phase-7/test_prefixes.py) |
| EvidenWeft-Archive | [b5062da](https://github.com/AporiFell/EvidenWeft-Archive/tree/b5062da5353084a6aa518ad736d2e37ffe4491e5) | [d1557b1 配对预算复算](https://github.com/AporiFell/EvidenWeft-Archive/blob/d1557b145b6733a948fcd5f4703be2dd156f8973/docs/research/visureach-system-evolution/phase-7/check_costs.py) · [历史留存边界](https://github.com/AporiFell/EvidenWeft-Archive/blob/d1557b145b6733a948fcd5f4703be2dd156f8973/docs/research/visureach-system-evolution/phase-4/provenance.md) |

对照源 [88d7bfe](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41)。同名包须按字节和安装文件清单双重识别。独立 rc.5 只作指定源码语义对照。其他候选、公开 npm、GitHub 发布附件、Windows、真实 DSH、真实 Agent 和私有 B0 未验收。正式 BM02 观察和 BM03/AKS 继续暂停。
