# 在 DSH 中核对一段视频

[安装和常见问题](../../video_observer_offline060/docs/SETUP_zh.md) · [下载与听对白](../../video_observer_offline060/docs/MEDIA_zh.md) · [独立 MCP](../../video_observer_offline060/docs/MCP_zh.md)

## 从一句话开始

> 打开 `D:/videos/demo.mp4`。帮我确认点击保存后有没有报错，给出时间和画面。

请把路径换成自己的视频。先说想核实的事，AI 才能据此选择画面。可以直接追问「再看提示消失前的半秒，放大右下角」。如果画面之间有空档，请让 AI 标出仍无法确认的部分。

## 如何核对回答

| 问题 | 可以追问 |
| --- | --- |
| 回答来自哪里？ | 分开列出原图里看到的内容和对白里听到的内容。 |
| 是否漏看了短暂的变化？ | 列出实际检查过的时间点，在空档里再取几帧。 |
| 能否回查某张图？ | 给出这张原图的时间和证据编号，重新读取原片核对。 |

## 切换或卸载

在 DSH 的插件列表里先停用当前版本。切换版本时，选择新目录安装并重新加载。卸载前保存仍需使用的配置、缓存记录和下载文件。

## 为客户端开发者准备的示例

普通对话不需要手动调用工具。[工具索引](../../video_observer_offline060/docs/TOOLS.md)列出了常用参数和返回结果。

<details>
<summary>展开查看高级工具调用</summary>

1. **打开视频并记录目标**
   - 用 `video_open({path})` 打开文件，用 `observation_goal({goal})` 记录需要核对的问题。
2. **元数据检索与初始取样**：
   - 用 `catalog_search` 浏览时间段、PTS 与提名维度；发现候选后调用 `delivery_request({ pts: [...], reason })` 读取原生原图。
3. **（可选）表达进一步观察需求**：
   - 当想查清"当前问题有哪些可能合适的测量能力及在本片中真实有多少支撑"时，调用 `requirement_query`（支持 1–3 条 `any`/`all` 条件、`yes`/`no`/`unknown`/`not_needed`、`excluded` 及 `weights_for`）。系统返回**全部兼容候选**，绝不强迫单选；如需详情可调用 `requirement_expand({ handle, ... })`。
4. **选择再采样或局部作用域调查**：
   - 已有局部上下文 A 想切换观测维度 B 或缩紧稀疏间隔 `max_gap_s` 时，调用 `context_resample({ source_dimension, target_dimension, max_gap_s, previous_result })`（保留 A 与回退能力）。
   - 想按不同索引视图或可选 CR-05 排序策略查关联线索而不加图耗，先经 `observer_guide({ capability: 'multidimensional_evidence' })` 解锁后调用 `evidence_views({ view: 'all', strategy: 'cr05' })`；若希望按变化中心配对前后非变化参照帧，可调用可选的 `reference_sample({ dimension: 'D2' })`（不强制）。
   - 想进行完整的层次化范围细化与子范围计算，先经 `observer_guide({ capability: 'scope_refinement' })` 解锁后使用 `amr_query` / `amr_refine`（支持 `time` / `space` / 嵌套细化与 `evidence_routes({ amr_node_id })`），或使用 `amr_scope` 绑定作用域与可选实验性 DACF 盲区间参考。
   - 想查看 Stage 18 Figure 1 空间支持域、原图映射缩放与计算根，调用 `relation_figure2({ pts })` 或 `evidence_routes({ channel: 'local_measurement', root })`。
5. **获取新原片证据并记录核验**：
   - 使用 `source_resample({ start, end, count, reason })` 直接按需要重解码真实源片区间获得新 `evidence_id`。
   - 调用 `observation_record({ action: 'create', kind: 'direct', content, evidence_ids, claim_scope: 'visual', reason })` 记入不可变修订链，并可用 `claim_verify({ revision_id })` 对照真实源视频独立重解码核实字节 SHA-256 与 PTS。

可运行完整代码示例见 [minimal_observation_example.mjs](examples/minimal_observation_example.mjs)。

</details>
