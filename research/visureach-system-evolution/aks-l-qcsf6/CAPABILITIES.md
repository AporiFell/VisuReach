# QCSF-6 能力矩阵与验收缺口

**PARTIAL。** 以下“已运行”指给定软件锁和受控输入上的真实调用，不代表模型判断正确，也不代表每个维度都有正例。接口、权限和页界限见 [INTERFACE](INTERFACE.md)，全帧路径见 [measurements.py](measurements.py)，专用原生路径见 [native_tools.py](native_tools.py) 和 [native_batch.py](native_batch.py)。

|能力 / 接入状态|实际调用与支持边界|
|---|---|
|VisuReach 独立观察、原件回查：已运行|固定 0.6 [原生 stdio](../../../video_observer_offline060/mcp_stdio.js) 的 video_open、observation_goal、catalog_search、delivery_request、claim_verify。原图单独交付并复解核验，图像尺寸、源身份、PTS、帧号不从发现缓存推断。独立插件不依赖此研究入口。|
|导航与元数据定位：已运行|overview / navigation 显式调用 catalog_search、wave_query、evidence_search、evidence_graph、change_search、change_triggers。只有绑定精确源的地址能用于后续 inspect。触发器与波形只是建议。|
|本地原生扩展：条件可用|专门的 native 批次实跑 evidence_routes（catalogue）、relation_figure2、appearance_search、visual_compare、change_triggers → change_recheck、source_resample → claim_verify。先授权、预约原图开销，再做操作；不在普通 discovery 内暗取这些原件。模板不覆盖所有工具参数、所有链接通道或全部宿主编辑功能。|
|原生 semantic_search：**BLOCKED**|锁定宿主返回 dependency_missing，未配套原生 semanticAssets（独立 ONNX 资产与运行环境）。QCSF 的真实 CPU CLIP 不能算作这一能力或自动替代。|
|独立稀疏提名：已运行|delta 取真实 RGB 网格差，ew 计算灰度 pair_metrics、点支持及 R0 出处。相邻采样点不是所有帧；低纹理和不适用保持未知。|
|全帧 D1–D6：已运行|锁定 EW [index_full_source](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/indexing.py) 使用 all_real_pts、原生窗口与提名。核对总帧、逐帧记录、单调 PTS。分页或维度筛选只作用于输出，不削减必要支撑。|
|关系组织与离散演化：已运行|[compute_relations](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/relations.py) 在全帧索引上实际执行 R0/R1/R3/R4、空间关系、跨帧见证和 E。按通道保留原始记录、比较根及不确定性，不推断连续物体身份。|
|DACF：实验性可用|dacf 复用全帧目录，另做 low_level_scan 所有相邻对和 4×6 tile，再用 plan_dacf_gap 输出双锚区间、原生 ROI、时间回退和不可用链路。不是硬排除或自动取图。|
|AMR：范围/局部空间已运行；现代时间按需路径 **BLOCKED**|amr 调用 refine_amr_scope，原生 xywh 检查，零自动附图。fine + ROI 用真实 guarded ROI D1–D3，保留整窗口支撑与全局配准，不等价于全局结果裁剪。无 ROI 的 fine 明示全帧索引后按请求闭区间投影。EW 的现代纯时间 index_demand_source 调用 nominate(requested=...)，0.6 的 [nominate](../../../video_observer_offline060/vendor/P2_24/if16_research/nominate.py) 不接受此参数，实测 TypeError；不偷换另一版本的 Python 模块。|
|PrediLoom 需求、检索、规划：条件可用|[RequirementForm 与 retrieve_candidates](https://github.com/AporiFell/PrediLoom/blob/9e212088c930bce2e02d24ef74dbc337ab0a0726/prediloom/retrieval.py) 用锁定 PL01 静态能力描述，非历史视频答案；C 与 null 保留不确定，明确匹配、可能匹配分列。PL03 joint select 对启用的 Q5 声明动作提供建议，不包含所有新增能力，不预测真实耗时、不自动执行。|
|AKS、AKS-L、QCSF、事件：已运行|[真实图文编码与独立选择](../aks-l-qcsf5/adapters/semantic.py)：QCSF-1 的 aks_l.locate，多问原余弦、竞争和候选；events 调原独立 nominate；aks 调已锁定原 frame_select.py 的批量选择。以 CPU CLIP 和 FFmpeg RGB 为配方，不声称 BLIP 或其他解码器数值等价。每次按查询保留维度、名次和读数，无统一评分。|
|编排、隔离、预算：接口已运行；模型有效性未验证|Q4 决策与 Scoped Exclusion + Q5 独立三账。外部 provider 自选下一步或停止；未提供时 BLOCKED。本轮固定轨迹检验接线，同址多次提名不增加证据根，模型上下文不足不删私账。没有无代理规则冒充 Agent。|
|CDE、字幕与批处理：版本隔离、已运行|原 0.6 核验与 rc.5 字幕分别开主机。后者使用真实同任务导出、原解析、逐次回执。另有显式 rc.5 批次，单任务最多 8 张原图，交付与独立核验分别解码；不将模型尚未请求的候选预读为观察。|
|Rust：条件可用|原整数批计算协议和 Python 逐条核对，仅显式启用；不替代通用视频执行、原件核验或语义选择。|

## 测试中实际观察到的边界

- [回归测试](test_checkpoint.py) 在依赖齐备时 14/14 通过。60 帧综合轨迹执行了 E，但产出为 0。另用 17 帧 FFV1 双纹理块靠近再分离的可复现控制：D1/D2/D6 提名 15/32/8，D3–D5 此例没有提名；R0/R1/R3/R4 各 34/140/140/138，空间记录 108，离散演化 28。后者证明有非空运行路径，不是自然视频质量验证。时间投影仅输出 PTS 200、400；ROI 控制保留完整 17 帧支持。
- 标准控制中 3 次字幕查询保留 3 份轨道引用、1 次导出；4 张原件与独立 FFmpeg 全流 RGB 逐张一致。原生重采样还发现传输 PNG 与源 PNG 的容器摘要不一定相同，分别核对 journal 附件和原件哈希，再比较解码后的全部 RGB；没有用两份容器相同代替来源核验。
- 持续保留 [Q5 反例](../aks-l-qcsf5/README.md)：单轮无重复不保证加速；批形状导致约 4.47×10⁻⁸ 的余弦差及近同分重排；按需局部采样可能损失覆盖；远距批解码可能增加已解码工作。模型只在任务内驻留；时钟、RGB、图文向量按同源同配方复用，候选/证据不跨版本。重用率和耗时不按阶段累加。

## 不在已接入范围

0.6 的对象/状态编辑、争议、派生裁剪、原生 OCR、外部来源授权、实时摄取等功能没有经本白名单全面包装；不能把原宿主注册工具数作为统一接口验收数。没有为 0.6 的语义检索补齐匹配模型或复用其他模型假装验收。现代纯时间按需分支需要匹配的整套版本边界后再测试。全帧目录、关系计算、任务历史及临时文件并非全局定额内存；长自然视频、高并发和生产级撤权传播未验证。保留既有核验，未引入下载、ASR、BM02/BM03 或付费推理。
