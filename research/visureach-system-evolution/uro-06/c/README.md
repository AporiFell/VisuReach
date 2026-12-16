# C：按输出最后写入点流式提交

基线：URO-05 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`，仅用于该版的隔离整源请求。入口 `with streaming.activate() as stats:`。沿用 URO-05 截断无关 dirty 引用、原生比较和全局 E、流式 gzip、SQLite 见证库及带摘要的 Q6 页。候选/测量不是证明；原图与独立核验未替换。

- **先排依赖再写输出。** 从固定的原生源码提取路由头，在最后发布时复核。每个比较仍输出完整 item，且每条候选在两个端点各出现一次。使用原有 `Pages.remaining`（所有已规划比较的双端引用计数），处理完一对才可能关闭其端点。输出必须遵守非空桶首次出现顺序，不是 PTS 排序或先关闭先写。只提交已关闭的连续前缀，将原始字节直接送至最终路由及页索引；未关闭的首桶会阻塞后续桶。
- **空间记录不可按单一 lag 提前提交。** 原生 paired_endpoints 有两轮 lag，且每轮双向。按原生 SpatialStudy 的窗口检查输入顺序和逐帧覆盖，拒绝越界目标，等该窗口内两轮均完成后才按首次出现顺序提交所有 C 记录。空间目标只引用该窗口的输入帧；严格单调 PTS 使后续窗口不能再向同桶追加。这不是另设事件边界。
- **最终路由流不替代全局历史。** E 见证、跨端点读、第三段首次成功判定、chains/extended 次序和全局去重仍由原路径处理。完整演化输出节点在原生去重后直接写 E 数组，不二次写库再读回。数据库继续保留见证、原链和 Q6 索引。所有指向正式路由的读取须等待发布完成；任何异常拒绝整次请求，不从 pending 恢复。
- **容量与代价。** `pending_cap` （默认 128 MiB）约束尚未提交的逻辑编码字节，重复端点按两份计，非 RSS 上限。某桶超过可用空间后，其余部分均按序写入原有 SQLite，读取检查摘要和行数，不让后续命中越过前一条溢出记录；冷尾直到任务结束才释放。另有字典与列表开销、单行编码、时钟、全局计划、单个窗口 trace/候选、像素页、SQLite、两臂见证缓存（`cap` 每臂 2 MiB 编码预算）及宿主自身成本。不能由此宣称整链恒定内存或零磁盘。
- **计时归属。** 提交分散在 `pairs_and_spill`、`spatial_and_spill`、`evo_routes` 内；`publish_routes` 只计最后收尾。细分 `proposal_drain_*`、`spatial_drain_*` 是前述阶段的子集，不再相加。前缀提交含路由、偏移、摘要、可能的尾部回读，但不含之前的编码或插入。`*_direct_bytes`、`*_peak_encoded` 是消息载荷，不是物理磁盘流量。只以完整请求判断性能。

## 正确性控制

继承 URO-05 的 Python、EW、FFmpeg、Node、只读研究 checkout、环境变量和磁盘临时目录。在本目录：

```bash
export PYTHONPATH="$URO5_RESEARCH/uro-05/agent:$URO5_RESEARCH/uro-04/relations:$URO5_RESEARCH/long-video/full"
python test_streaming.py -v
python test_streaming.py --live 134217728
python test_streaming.py --live 0
```

5 项单元控制已通过，覆盖前缀阻塞与倒序关闭、混合溢出、非 ASCII、损坏页、未完成支持及错误地址。[两次活体验证](controls.jsonl) 使用固定的 51 帧生成控制，不是自然视频或性能跑分。`cap` 字段在控制记录中指 pending_cap，见证预算不变。两个设置均通过原生 routes、压缩 measurements、整链摘要及独立原图核验，并逐条对照了 1,687 条可查询记录。SQLite 文件分别 3,121,152 与 9,195,520 B；后者强制溢出，是正确性对照，不是默认策略。测试额外完整解析输出，不计入主实验。
