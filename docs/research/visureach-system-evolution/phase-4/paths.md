# 第四阶段 · 工具发现的实际入口与对照

**优先把现有能力的用途、前置条件、不能证明什么和失败后的选择一起交给调用者。** [按问题查工具](field-guide.md)提供研究用说明。以下结果来自本地源码和真实 stdio。未安装 npm 发行物。研究建议器不在插件导入路径上。

## 谁调用了谁

| 版本 | 代码入口和实际行为 |
|---|---|
| 基线 [88d7bfe](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41) | [MCP](../../../../video_observer_offline060/mcp_stdio.js#L8-L69) 调用离线 index.js，启动 [index_video.py](../../../../video_observer_offline060/python/index_video.py#L14-L23) 使用内置 P2_24。注册 32 项，`observer_guide` 提供七个主题及每工具说明。无 requirement_query、requirement_expand 或 observation_query。README 的[可选依赖](../../../../README_zh.md#L69)和[配置说明](../../../../video_observer_offline060/docs/SETUP_zh.md#L21-L22)覆盖其他版本。应核实际注册和输入 Schema |
| 独立对照 [9b3a8d9](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf) | `npm/visureach` 源清单 0.7.0-rc.5。[MCP](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/mcp_stdio.js#L26-L30) 默认进入静态 IC-01。42 项。可选动态宿主看 [ic01_plugin.js](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/ic01_plugin.js#L18-L51)。初始 12 项，按会话经指南披露。[公开目录](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/docs/TOOLS.md#L31-L36)介绍部分高级工具，未穷尽注册表 |
| 集成线实际依赖 | [绑定记录](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/docs/ALGORITHM_BINDING.md#L71-L90)指定 [EvidenWeft 323df66](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) 和 [PrediLoom 9e21208](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726)。[桥接脚本](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/ic01_bridge.py#L16-L60)校验显式包目录。运行时指纹覆盖算法和解码环境的一部分，另行固定 PrediLoom 和产品 SHA |
| 历史原型 | 研究分支的 [PL-03](https://github.com/AporiFell/PrediLoom/blob/97d73c8d60bee039ae5c8aacf00e752a7e09d968/pl03/planning.py#L53-L113) 处理有限签名和声明的覆盖目标。EvidenWeft 的 [p224](https://github.com/AporiFell/EvidenWeft/blob/9054b699f0ad2650e94067e106ff9f67a3020b59/p224_research/mcp_server.py#L25-L56) 读取预制包。基线产品不直接调用这两处 |
| 本轮原型 | [trials.py](../../../../research/visureach-system-evolution/phase-4/trials.py) 在客户端读取需求和已查证据，调用研究分支 PL-02/03 选项、EW 研究状态与基线 MCP。[discovery.py](../../../../research/visureach-system-evolution/phase-4/discovery.py) 单独核对 rc.5 的真实 PL-04 → 现有工具 → EW → 原图 → 核验链路。两组数据分开报告 |

两版工具表按 `tools/list` 数组顺序、JSON 字典键排序、UTF-8 编码取 SHA-256。基线为 `580fd5d45ee316ad6386727928e33b7d3cfc270cd490188335b259eb0ddd8fc0`，对照为 `6d2256dcef365fb8b9a96bf94072373433a1ebab8ebd08b153777b5872b59792`。[运行说明](../../../../research/visureach-system-evolution/phase-4/README.md)给出版本检查和复跑方法。

## 真实需求检索能否找到合适工具

[requirement_query](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/ic01_tools.js#L128-L234) 把表单传给[固定能力表与 PL-04](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/python/ic01_bridge.py#L100-L207)。PrediLoom 返回兼容配置，JS 在 progressive 结果上加 tools、capability_ids 和 activation。激活后还需校验工具的输入条件。full 模式从 options 读取 methods。本次实测七个公开需求属性，预期由源码能力表事先指定。

| 信息需求 | 兼容配置数 | 对应方法（同一配置可含多种方法） |
|---|---:|---|
| local_change_detection | 5 | catalog_search、wave_query、evidence_views、evidence_routes、relation_figure2、context_resample、reference_sample |
| spatial_context_support | 2 | evidence_routes、relation_figure2、visual_compare、compare_object_views |
| temporal_evolution_tracking | 2 | evidence_routes、amr_query、amr_refine、amr_scope |
| hierarchical_refinement | 1 | amr_query、amr_refine、amr_scope |
| separated_reference_candidates | 1 | reference_sample |
| ordered_retrieval_views | 1 | evidence_views |
| pixel_level_verification | 2 | delivery_request、source_resample |

- 空表返回 29 个属性、11 个能力配置。七种需求均返回预期配置，方法均已注册。仅对同一绑定、同一可用性、单个正向无权重需求，用空表的 support、unknown_support 经 PL-02 直接筛选，也能逐项复现这七次调用的**配置 ID、确定性和方法顺序**。另查 physical_identity 得到四项 possible_with_unknown，投影同样保留四项。不能用投影代替表单条件摘要、详情句柄、联合约束、实测权重、动态披露或执行验证。
- unknown 与 not_needed 同时给出时仍有 11 类。physical_identity 同时要求 yes 和 no，联合结果为零。pixel_level_verification 排除 resample 后只剩 delivery_request。局部变化和像素核验放入一个 all 条件得到零类，any 得到七类。分别解决两个目标才保留两类证据责任。该 any 条件的 progressive 和 full 对应结果一致。
- 一次 `requirement_expand` 核对了 reference_sample 的理论支持。开发时曾误读默认回复的 option 字段，按[实际返回形状](https://github.com/AporiFell/PrediLoom/blob/9e212088c930bce2e02d24ef74dbc337ab0a0726/prediloom/disclosure.py#L215-L246)修正。动态披露用现有 verify_ic01.mjs 复核，初始 12 项，静态回退和 MCP 各 42 项，显式原图 4 张，自动附图 0 张。宿主测试使用会话替身。
- [observation_query](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/ic01_tools.js#L585-L616) 直接用词表和显式参数选择维度与关系。它没有先调用 PrediLoom。实测“静态读数”取 D6，“文字”取 D2，显式 D6 可覆盖。返回的[八条进一步调查路线](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/ic01_tools.js#L821-L843)不含上表中八种方法，包括 reference_sample、evidence_views 和 context_resample。该固定列表不是完整能力清单。这里检验了可达性，没有测人或模型阅读后会不会主动使用。

### 从需求到一次有依据的原图请求

沿用第二阶段 indicator 开发片，源 SHA 为 `7a17c1b113d8ed36e9faad4e8e51ebbfe29a5c5a067eb8d7881c2eed79dbfa97`。在 rc.5 上指定原生框 [16,16,48,48] 和闭区间 [1000,1750]，时基 1/1000。

1. 对该范围先 lookup_only，后实算，再 lookup_only。结果依次为 uncomputed、candidates、candidates。最后一次目录命中且候选与实算一致，三次都没有原图交付。
2. 另查 D6 载体上的 D2、D6 权重。初次未算，明确 measure_weights 后获得数据，回读相同。范围内仅四个源点，这次权重计算仍报告解码输出 16 张分析栅格，回读为 0。全局 D2 在两个 D6 点均通过。对区域 D6，两个点均为未知，区间 [0,1]。下界 0 不能解释为事件不存在。
3. 从需求返回的方法中调用 reference_sample，得到 1000、1250 两个建议点。另调用 evidence_views，再由 evidence_detail 读取已存结果的字段目录。以上全程零图。选取第一个建议点，记录目标，经匹配到的 delivery_request 读取一张原图，独立比对 RGB、claim_verify、observation_review。合成标记为绿色。known_pts 只排掉已读的一个候选，交付数仍为一，1250、1500、1750 仍未读。

单次工程对照，串行工具往返与 UTF-8 文本字节分别记。第一、二行都是第三行的子集。开片和握手未计入。测的是接口工作量，不能估计未知任务里哪些发现步骤会被选择。

| 操作 | 调用数 | 毫秒 | 文本字节 | 原图 |
|---|---:|---:|---:|---:|
| 空表目录 | 1 | 71.27 | 10,371 | 0 |
| 七个单需求 | 7 | 468.78 | 45,844 | 0 |
| 合计含一次展开 | 9 | 596.57 | 56,692 | 0 |
| 未知、排除、复合与返回模式对照 | 7 | 414.99 | 53,168 | 0 |
| 目标映射、按需测量、参照、视图与详情 | 12 | 2,421.82 | 62,594 | 0 |
| 显式单点、验证和已读范围回查 | 6 | 216.38 | 10,353 | 1 |

## 基线上哪些调用可以省

[exercise.py](../../../../research/visureach-system-evolution/phase-4/exercise.py) 对照基线的 12 个已建模工具，逐项读取指南、恢复建议、例子和边界，检查角色所需输入字段。工具名字和角色映射是人工审计的。基线的真实 [preview](../../../../video_observer_offline060/integration.js#L35-L75) 省略了一部分字段。以同源 5625 → 5750 的 `visual_compare` 为例，已有成功结果，仅需 `channels/exposure_mean/0` 时，直接用 [evidence_detail](../../../../video_observer_offline060/integration.js#L138-L142) 读取。比较重复计算再取该字段，五轮交替先后。

| 已有结果后的请求 | 五次往返合计各自的毫秒数 | 每次中位数 |
|---|---|---:|
| 只回读一个字段 | 6.039、3.408、3.599、3.903、3.799 | 3.903 |
| 重算同向帧对再读同一字段 | 226.411、199.885、252.774、244.350、230.497 | 230.497 |

两组取到的数值相同。重算结果引用及紧凑回复相同。反方向的根与引用均不同。上述对照不含首次计算，也不支持省略主动争议复算或独立重解。

同一脚本还验证了[局部图前提](../../../../video_observer_offline060/integration.js#L152-L181)。对 5750 的帧对测量已完成，增量关系查询仍要求 original_required。显式读图后可以取得局部关系，物理身份或接触仍为 unknown。一次原图、一次同父裁图及一次主动重看，两个原图交付槽只有一个视觉根。引用范围、共享根和语义判断分别检查。
