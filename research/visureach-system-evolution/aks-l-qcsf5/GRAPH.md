# QCSF-5 计算依赖与资源边界

各能力均可独立关闭。Agent 是外部决策提供者；预设轨迹只是对照，没有验证模型的观察策略。实线是已运行路径；虚线是版本兼容边界。

```mermaid
flowchart TD
  file["受权源：SHA、流、时基、任务修订"] --> auth["宿主授权与源前后校验"]
  actor["外部 Agent 或可复现预设轨迹"] --> api["Q5 Runtime / Q4 决策协议"]
  api --> D["Discovery：调用、扫描、特征、候选上限"]
  api --> O["Observation：原图回查尝试上限"]
  api --> C["Context：累计 JSON 字节和展示图像"]
  auth --> D
  D --> clock["任务内精确时钟，可复用"]
  D --> plan["PrediLoom PL03 需求与计划建议"]
  clock --> read["按原始地址批读 RGB；有界缓存"]
  clock --> amr["EvidenWeft AMR：范围与候选"]
  read --> motion["变化、R0 测量及关系出处"]
  read --> clip["CLIP：共享预处理、视觉向量、模型驻留"]
  D --> query["CLIP 查询组；相同文字可复用"]
  query --> field["QCSF 查询条件语义场"]
  clip --> field
  field --> peaks["AKS-L 原生峰"]
  field --> events["QCSF-2 事件提名"]
  field --> aks["原 AKS CLI：同任务批量选择"]
  plan --> store["独立算法输出与候选账本"]
  amr --> store
  motion --> store
  peaks --> store
  events --> store
  aks --> store
  auth --> O
  O --> native["未修改 VisuReach MCP 原图与独立回查"]
  native --> evidence["不会因候选更新而删除的证据回执"]
  store --> C
  evidence --> C
  C --> actor
  D -.显式兼容接入.-> sub["rc.5 兼容会话：P10 字幕单次导出"]
  sub --> store
  native -.不同版本宿主不共享时钟及证据缓存.-> sub
```

|算过的东西|允许共享|保持隔离|
|---|---|---|
|时钟、展示序、整型 PTS|同已授权任务、真实源哈希、流、时基/探测配方|临时老引用或另一个 MCP 版本不能继承；区间不能默许扩大|
|原始解码 RGB|同源、流、整数地址、解码配置和像素配方；任务内有界保留|独立原图核验不能使用提名解码缓冲证明自己的结果|
|CLIP 向量|同模型修订、资产锁、解码、预处理、地址；多问/多轮可共享|EvidenWeft 灰度/几何与其他模型向量不等价；候选评分不统一|
|轨迹、局部排除|同一地址可合并索引，原意见按算法、调用和查询保留|没找到、分值低、不适用、没进入上下文不能全局删除|
|原图、字幕凭证|独立回查后按预算向 provider 披露|字幕不证明视觉发生；跨宿主不重签或共享票据|
|模型和进程|同一任务可留驻；原 AKS 多查询可在同一支持上批量调用；共享实例可串行保护状态|不为缓存命中悄悄改采样；并发是工程准入，不是默认节省 CPU|

优先减少完整请求中的模型加载、视觉重复、时钟探测和分批开销，不先优化候选排序。只有实测占比稳定、并且有等价 Python 对照，才研究 Rust。缓存容量是有效载荷口径；峰值内存须测实际进程树。原图预算也不能用披露字节量替换。
