# Checkpoint 的计算依赖与生命周期

下图把「可接入」与「共享过」分开。外部 Agent 是决定提供者，不是本轮被测对象。虚线代表可另启、跨版本隔离或未接的路径。

```mermaid
flowchart TD
  root["已授权源 / SHA / 流 / 整数 PTS / 授权代次"] --> grant["宿主：每步核权、检查修订"]
  provider["外部 Agent 或固定回归动作"] --> dispatch["Q6 Checkpoint → Q5 预算与 Q4 编排/局部判断"]
  grant --> dispatch
  dispatch --> discover["Discovery：真实算法、采样与发现预约"]
  dispatch --> observe["Observation：原图回查次数"]
  dispatch --> context["Context：累计披露字节及图像"]
  discover --> sparse["稀疏路径：按需时钟与精确地址"]
  discover --> full["全帧路径：原 EvidenWeft D1–D6"]
  discover --> plan["PrediLoom 既有需求/检索/规划"]
  sparse --> rgb["同任务时钟与批解码 RGB；有界复用"]
  rgb --> motion["RGB 差与相邻支持的 EW 测量"]
  rgb --> clip["锁定模型/预处理：CLIP 实测"]
  clip --> field["QCSF 语义场"]
  field --> select["各自的 AKS-L、事件、原 AKS 队列"]
  full --> full_index["真实帧池、原指标、索引和出处"]
  full_index --> rel["关系组织及演化"]
  full_index --> dacf["DACF 盲区建议"]
  sparse --> refine["AMR 时间和空间；可显式局部再测"]
  observe --> original["原版 VisuReach MCP：交付原件并独立复解"]
  discover --> nav["原版 VisuReach 导航和定位"]
  discover -.版本专用.-> text["rc.5 + P10 字幕会话"]
  text -.不共享授权、时钟、RGB 或证据.-> original
  select --> ledger["按算法和调用保留原意见/出处"]
  motion --> ledger
  full_index --> ledger
  rel --> ledger
  dacf --> ledger
  refine --> ledger
  plan --> ledger
  nav --> ledger
  ledger --> context
  original --> proofs["原图回执账本"]
  proofs --> context
  context --> provider
  optional["Rust 原算子试验：显式、独立、有界"] -.非原图/定位的默认后端.-> dispatch
```

|依赖层|必需计算|按需或可复用|仍保持独立|
|---|---|---|---|
|授权与修订|受信宿主每次新动作前后校验；撤权不能靠过滤结果弥补|仅允许同一授权界内的任务材料|派生缓存不扩大授权，不跨源、流或版本|
|全帧发现|选择全帧测量就保留算法要求的所有真实帧，不用稀疏格替换|同会话全帧索引可以被关系、DACF 消费|各算法原生关系与演化仍按其原范围做；不是把稀疏 RGB 特征充当全帧测量|
|稀疏发现|精确 Probe 时钟、地址与输入配方|同源同任务下可批量读取 RGB；相同 CLIP 模型、预处理、地址可复用向量；新查询仍算自己的语义场|EvidenWeft 几何/灰度不是可互换的 CLIP 特征；未授权源或未经证实配方不共用|
|导航和细化|执行被显式调用的原工具，不假定假设结论|已有 catalog 可供筛查；AMR 在授权时间、原生坐标执行细化|候选、测量、派生 ROI 和证据票意义不同|
|回查和披露|原件独立核验；期望、状态、票据和上下文分别记录|同一已观察地址可在后续轮按预算披露；未披露不删除|原件核验不可用提名缓冲自证；两次命中同原件不算双见证|
|字幕与批量路径|仍用原解析规则，保留字幕源和轨道凭证|rc.5 任务内单次导出；稠密批量送图/核验另由已有研究版本验证|字幕不是图像事件；该模块不与另一个 MCP 版本共享控制权或证据|
|可选后端|默认无 Rust 编译或进程工作|隔离原算子作为显式选项，保留精确整数 ABI|不自动接管解码、语义打分、原件交付和核验|

发现预算上的采样点和帧问对是声明成本，不是墙钟或真实底层解码次数。全帧及外部原版管线有不可通过有限估计保证的工作量，必须明确记录。进程树采样峰值不是各进程历史峰值相加，姿态/精度/索引策略不因压低该数字而改变。

## 同一入口的专用操作员路径

普通 JSONL provider 只能提出本次允许的发现与单地址回查。原版深层工具经同一 Checkpoint 的 native 接口显式启动：appearance、compare、Figure、evidence routes、triggers/recheck 与 source resample 可能需要原像素。启动前同时预留发现、候选和原图席位，验证原生结果或单独回执，直接交给受信操作员，不算向模型披露。rc.5 batch 事务同样检查所有已提名原图地址和字幕请求，不向 provider 预取原图，不把 0.6 主宿主的回执借给 rc.5。

全帧索引后 AMR 时间投影和真正按需计算是不同的依赖边：当前版本只能保证前者。原版 0.6 语义检索有明确依赖缺失，不从 QCSF 语义场连一条替代箭头。两项均为正式冻结阻塞。
