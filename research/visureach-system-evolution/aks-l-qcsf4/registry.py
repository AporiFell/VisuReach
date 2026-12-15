"""Static capability audit. Inventory is NOT live availability, authority, or a dispatch map."""
from copy import deepcopy
import json

BASELINE = "c2c03b40a813a354e9caab31c30799c2cc48cb3c"
BASE = "https://github.com/AporiFell/dsh-visureach/blob/" + BASELINE + "/"
R = BASE + "research/visureach-system-evolution/"
V = BASE + "video_observer_offline060/"
EW = "https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/"
PL = "https://github.com/AporiFell/PrediLoom/blob/9e212088c930bce2e02d24ef74dbc337ab0a0726/"
UP = "https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/"
Q1 = R + "aks-l-qcsf/"
Q2 = R + "aks-l-qcsf2/"
Q3 = R + "aks-l-qcsf3/"
ARCHIVE_KEYS = ("aks", "overview", "peaks", "events", "delta")


def _spec(status, availability, role, dimensions, inputs, outputs, requires, limits,
          cannot, cost, shared, parallel, *code):
    return dict(status=status, availability=availability, role=role,
                dimensions=dimensions.split(), inputs=inputs, outputs=outputs, requires=requires,
                limits=limits, cannot=cannot, cost=cost, shared=shared, parallel=parallel, code=list(code))


REGISTRY = {
    "aks": _spec(
        "IMPLEMENTED", "ARCHIVE_ADAPTER", "原版 AKS 选择器，在同一问内平衡高分与分段覆盖。",
        "语义定位 时间分散", "查询对应的分数与展示序号", "按展示顺序返回的地址，不按置信度排序",
        "外置哈希锁定的 frame_select.py、NumPy、Q3 实测列；本适配器仅 K=4、depth=2",
        "按候选数二分，不按真实时长；叶配额向下取整，可欠填。非原版全链提取。",
        "不能判断目标存在性、动作、因果或反驳其他查询。",
        "每问一次独立进程、JSON 与逐层 top-M；不含生成分数的成本。",
        "仅同问、同源、同模型与预处理的已测分数和对应地址。",
        "每次独立临时目录；限制外层并发及 BLAS 线程。",
        UP+"frame_select.py#L22-L116", Q1+"selector.py#L39-L61"),
    "overview": _spec(
        "IMPLEMENTED", "ARCHIVE_ADAPTER", "VisuReach catalog_search 概览，按池内次序取代表点。",
        "时间跨度 全局浏览", "有序授权池与页大小", "首尾及近等索引间距的地址",
        "已筛选的同一有序池。适配器仅镜像 overview 取位，不重建目录。",
        "非等时保证，只有一席时取首点；不读取像素或句义。",
        "不能以未入概览否定短事件。",
        "已有池取位 O(K)，校验池 O(N)；不等于 video_open 成本。",
        "只读目录池、PTS。", "同绑定只读池可并发；完整宿主的绑定与日志另受约束。",
        V+"index.js#L810-L911"),
    "peaks": _spec(
        "PROTOTYPE", "ARCHIVE_ADAPTER", "AKS-L / QCSF-1 分散余弦峰（Q3 A，不是原版 AKS）。",
        "外观 语义定位 分散回查", "Q3 查询 ID、实测场及其原提名", "该问原峰、余弦、建议复查范围与局部放弃",
        "Q3 固定提名；K=3 取原四席前三，K=4 全取。",
        "时间邻近不代表重复；稀疏支持和持续强干扰会漏掉短事件。",
        "不能用低分或未命中否定候选。",
        "回放读表、校验和局部半径比较 O(NK)；新生成另需编码与排序。",
        "QCSF 场、时钟、同版本图像向量。", "只读快照可并行；同一在线 Session 串行。",
        Q1+"aks_l.py#L179-L219", Q3+"scope.py#L149-L193"),
    "events": _spec(
        "PROTOTYPE", "ARCHIVE_ADAPTER", "QCSF-2 视觉组与竞争差提名（Q3 B），独立输出。",
        "外观变化 不同阶段 竞争解释", "同问原始场、视觉向量；回放使用归档组和指定 K 的结果",
        "候选、局部组跨度与本队排除", "冻结 Q3 查询和 K=3 或 4，不能跨预算截断重排",
        "分组可错误合并或拆分；共用 CLIP，不是独立传感器。",
        "不能断定事件边界、语义真值或竞争者消失。",
        "回放校验和分组检索；实时版本另需向量分段及每问 K 次扫描。",
        "同源同版本视觉向量、采样场与分组。", "仅核对绑定后只读并发；生成过程不得修改共享场。",
        Q2+"events/__init__.py#L45-L108", Q3+"scope.py#L149-L193"),
    "delta": _spec(
        "PROTOTYPE", "ARCHIVE_ADAPTER", "Q3 C：相邻实测点 32×18 RGB 绝对差排序。",
        "大幅外观变化 切换提示", "相邻支持地址与对应格点或已测差值", "右端候选、变化量与本队排除",
        "首点无前驱，至少需两点；不读自然语言语义。",
        "受机位、光照与采样间隔影响；格点可能错过小目标。",
        "不能推断特定对象、运动方向、镜头身份或异常原因。",
        "格点计算 O(32×18×3×N)，回放排序 O(N log N)。",
        "同批解码的格点，不得从视觉嵌入虚构 RGB。",
        "回放只读可并行；原 ChangeTap 改类方法，仅可在单线程隔离进程使用。",
        Q3+"collect.py#L40-L78", Q3+"scope.py#L149-L193"),
    "aks_extract": _spec(
        "IMPLEMENTED", "BLOCKED", "上游 AKS 视频到问帧分数；与选择器分开审计。",
        "语义相关性", "原片、查询、视觉与文本模型", "每问帧序号及模型相关分数",
        "外置代码、模型资产与适配环境；本轮未提供实时推理栈。",
        "平均帧率取整步进非精确时钟；不同分支的模型含义不同。",
        "不能以重放分数冒充重新抽帧、重新编码或 QA。",
        "原路径按问重复打开、采样与图像推理。",
        "只可在验证模型结构后复用问无关投影，不能复用已融入问题的输出。",
        "独立读取器及受限模型实例；需先核实内存。",
        UP+"feature_extract.py", Q1+"selector.py#L69-L100"),
    "qcsf": _spec(
        "PROTOTYPE", "BLOCKED", "AKS-L 查询条件语义场：按真实 PTS 分箱、可选邻点细化、联合计算多问。",
        "竞争对象 竞争假设 多尺度 定位缺口", "任务绑定源、时钟、查询组、预算与评分器",
        "各问分布、对手差、未测区间与独立峰；关系/冲突可为空",
        "实时需要锁定 CLIP、解码器与受信 Session；回放只能使用已有查询。",
        "细化依赖已有种子；无竞争项和差值为零不同；未采间隙仍未知。",
        "不能把余弦当概率、低分当反证或邻点当独立事件。",
        "模型与时钟启动、U 个新图像编码、文本编码、N×Q 内积和逐问排序。",
        "任务内受限 LRU：时钟、RGB、图像与文本向量；版本变化或失败按实现失效。",
        "同一 Session 持锁串行；并发消费者使用已冻结的派生数据。",
        Q1+"aks_l.py#L88-L220", Q2+"reuse/session.py#L145-L223"),
    "lab1": _spec(
        "PROTOTYPE", "FIXTURE_ONLY", "LAB-1 无模型的角色、竞争端口与路径定位器。",
        "固定模板 竞争角色 几何细化", "合成 RGB、登记的查询和调试臂", "角色框、源地址、未决解释",
        "固定 48 帧及已知颜色、纹理规则", "不是通用物体检测器，不接自然视频。",
        "不能把定位框命中当作机制核实。",
        "源像素扫描与多尺度探针，联合臂可少扫。",
        "同次只读像素场。", "独立样本可并行；同族变体不算独立样本。",
        R+"aks-l-rust/lab1/locator.py#L1-L166"),
    "aks_l_general": _spec(
        "DESIGN", "NOT_DISPATCHABLE", "开放世界中针对信息缺口提出新观测维度。",
        "解释分歧 因果鉴别", "问题、竞争解释、待核实的角色", "待核实的观测计划",
        "需要独立可识别的观测与可执行查询。", "子能力已有原型，完整通用能力未建立。",
        "不能以理论可分性声称已找到因果机制。",
        "未建立开放任务预算。", "可引用已核实的观测索引，不能复制证据权。",
        "先解析依赖，再排定无依赖的询问。", BASE+"docs/research/visureach-system-evolution/aks-l/README.md#L7-L62"),
    "visureach_index": _spec(
        "IMPLEMENTED", "HOST_ONLY", "VisuReach 携带的 P2_24 副本，启用的 D1–D6 独立提名与目录合并。",
        "局部区域 差异 关系 视点 未决 时间覆盖", "已授权原片、采样和窗口参数", "采样池、提名目录、导航线索及源时钟元数据",
        "产品 video_open、FFmpeg 和视觉依赖", "采样池与提名子集不同；非外部仓库当前运行时。",
        "不能把目录标签当语义事实。",
        "解码、窗口内配准和比较、合并与导航建索引；非单次概览。",
        "同版本采样池、目录、根与时钟。", "共享只读已完成目录，写缓存须服从宿主锁。",
        V+"python/index_video.py#L26-L99", V+"vendor/P2_24/if16_research/nominate.py#L184",
        V+"vendor/P2_24/if16_research/select.py#L25-L46"),
    "visureach_change": _spec(
        "IMPLEMENTED", "HOST_ONLY", "wave_query / change_search 导航及 change_triggers / change_recheck 复查。",
        "变化窗口 未采间隙 触发回查", "已绑定目录、范围；复查还需要触发回执与采样密度",
        "候选区间、测量、根与弃权", "有对应触发或元数据，复查需可读原片",
        "导航和真实反馈成本不同；未询问的区间不自动获得覆盖。",
        "不能以相邻两帧推断连续过程或时间因果。",
        "目录筛选、配对计算；重查另需选时与逐帧解码。",
        "时钟、同向配对测量、目录根。", "触发先于复查；只读独立窗口才可并行。",
        V+"index.js#L916-L1036", V+"integration.js#L183-L214", V+"python/p217_runtime.py#L198-L269"),
    "visureach_pair": _spec(
        "IMPLEMENTED", "HOST_ONLY", "以外观锚点检索、比较精确帧与已登记局部视图。",
        "外观对应 图像位移 局部状态", "精确 PTS、原始像素或 ROI 与候选视图",
        "appearance_search 匹配，visual_compare 及 compare_object_views 局部结果",
        "原像素可解码；坐标、重叠范围与配准有效。", "可能弃权；重复纹理、遮挡与视差可能误导。",
        "不能合并物理身份、确定接触或三维运动。",
        "锚点比目录或单对配准、SIFT 与残差。",
        "精确原图、同根视图、坐标变换。", "先完成相应回执；独立对在内存许可时并行。",
        V+"integration.js#L215-L224", V+"python/evidence.py#L24-L81",
        V+"observation_tools.js#L69-L158"),
    "visureach_links": _spec(
        "IMPLEMENTED", "HOST_ONLY", "按区域、关系或证据根导航；组织图与历史状态。",
        "来源关系 版本 核实路径", "目录、原图回执或修订 ID", "证据检索结果、关系图、路由与冲突线索",
        "已绑定同源记录；增量图需要已交付原图。",
        "共享根不是独立证据；记录关系不等于现实关系。",
        "不能用图可达性证明物体同一或事件因果。",
        "目录、历史和图扫描，增量测量另需原图。",
        "目录、绑定根和修订引用。", "先取一致快照；修订和依赖操作按序。",
        V+"integration.js#L157-L182", V+"integration.js#L225-L285",
        V+"navigation_links.js#L78-L154", V+"observation_tools.js#L159-L219"),
    "visureach_original": _spec(
        "IMPLEMENTED", "HOST_ONLY", "delivery_request / source_resample 精确原图交付与现有核验路径。",
        "原图查验 重新取样 证据范围", "授权源、PTS 或回查区间、宿主图像通道",
        "图像、来源、交付回执和引用校验结果", "宿主准入、源校验、同会话账本及有效引用",
        "需要显式交付；裁剪继承原根。",
        "不能用引用有效性证明语义为真。",
        "独立源读、解码、像素交付及账本核查。",
        "可复用宿主允许的原图材料，不可转授回执。", "核查须跟随交付，独立解码须受宿主约束。",
        V+"mcp_stdio.js#L9-L38", V+"index.js#L1437-L1827", V+"integration.js#L377-L431"),
    "visureach_semantic": _spec(
        "IMPLEMENTED", "BLOCKED", "semantic_search 的区域级 ONNX CLIP 检索。",
        "文本到区域 语义相似", "文本与目录区域", "相似度、分析框、源时刻和候选",
        "本轮没有匹配的 ONNX、分词器及保留分析图配置。", "区域和输入预处理不同于 QCSF 全图。",
        "不能将 Q3 分数代入，也不能判断对象缺席。",
        "文本编码和逐区图像推理。", "相同裁剪和预处理下的向量有潜力；现路径不保证。",
        "受限于模型实例和工作集；未验证并发。",
        V+"integration.js#L302-L315", V+"python/evidence.py#L83-L118"),
    "visureach_text": _spec(
        "IMPLEMENTED", "HOST_ONLY", "frame_ocr 和明确指定 subtitle 的 video_text_search。",
        "画面文字 内嵌字幕", "精确帧 / 授权源与时间和文本", "带坐标的识别项或带时间的字幕项",
        "OCR 依赖可用语言与识别器，字幕需可读轨道；本轮不含 ASR。",
        "识别可错，字幕与画面可能冲突。",
        "不能以字幕证明视觉事实或以未找到字幕证明未发声。",
        "像素解码与 OCR 或字幕轨导出、解析、检索。",
        "相同授权源的帧或已解析轨可研究复用，非默认缓存。",
        "独立帧或轨可分离；同一导出不可并发重复。",
        V+"integration.js#L317-L336", V+"python/evidence.py#L129-L187"),
    "evidenweft": _spec(
        "IMPLEMENTED", "EXTERNAL_ONLY", "外部 EvidenWeft：采样、提名、图像关系与离散演化组织。",
        "局部点组 参照关系 离散演化", "匹配版本运行时、授权源、比较根、时钟", "D1–D6、R0/R3/R4 关系及可追溯演化",
        "需要对应源时钟、有效支持与适用参照；本轮未绑定外部运行时。",
        "独立仓库提供的接口不能推定存在于产品副本或归档中。",
        "不能以轨迹相连证明物理身份或连续因果。",
        "源扫描、配对、特征、参照拟合与关系连接。",
        "源时钟、同配置像素、受支持的点与比较根。",
        "测量按源分片；演化只能在有效比较及共享根就绪后执行。",
        EW+"capabilities.py#L19-L98", EW+"indexing.py#L22-L107", EW+"relations.py#L624-L714"),
    "amr": _spec(
        "IMPLEMENTED", "EXTERNAL_ONLY", "外部 AMR 原生时钟范围细化；不是自动取帧器。",
        "局部时间 空间 嵌套范围", "源、闭区间 PTS、可选原生 ROI 及层级",
        "有界候选地址与适用域，自动附件数为零", "需要有效原生时钟、ROI 和上级许可交集",
        "外部函数校验几何而非父授权；和 QCSF 邻点、Rust 票据均不同。切勿混用半开边界。",
        "不能凭细化记录视为已观察、解除遮挡或新增证据根。",
        "无绑定时先探测；有绑定时遍历时钟和输出候选。",
        "受信的原时钟与源版本。", "父范围先成立；裁剪到许可内的独立子范围可并行。",
        EW+"dacf_amr.py#L200-L232", EW+"capabilities.py#L93-L98"),
    "dacf": _spec(
        "PROTOTYPE", "EXTERNAL_ONLY", "DACF 根据累计变化量建议再看哪些间隙。",
        "变化盲区 建议复查", "已测轨迹、跨度及源清单", "候选间隙和范围建议",
        "需要真实度量支持与时钟。", "实验入口；显著干扰会误导，极短片段仍可能漏掉。",
        "不能据此自动跳过其他区间。",
        "累计测量和候选间隙排序。", "同配置已测差异、时钟。",
        "先有测量，独立范围可并行。", EW+"dacf_amr.py#L11-L164", EW+"capabilities.py#L102-L110"),
    "prediloom": _spec(
        "PROTOTYPE", "EXTERNAL_ONLY", "离线有限识别、声明需求覆盖和共享成本规划。",
        "待辨识解释 资源分配", "假设、可用动作与权重、预算", "查询计划或下一调查步骤",
        "有限动作与目标定义明确。", "本轮不是在线决策模型；静态声明可能不符合实测。",
        "不能把覆盖或推算成本当作已观测证据或真实 Agent 表现。",
        "联合模式可枚举预算以内子集。", "声明的重合操作、已支付操作集合。",
        "无依赖动作才可并发；自适应选择等待回读。", PL+"pl03/planning.py#L18-L105"),
    "rust_batch": _spec(
        "PROTOTYPE", "FIXTURE_ONLY", "隔离 Rust 批量后端，针对特定整数协议。",
        "精确时间 稀疏评估 几何 调度算术", "原型行、查询及票据", "确定性派生记录与保留队列",
        "先证明负载适用和同算法输出等价。", "不等同于实装 AMR 或任意 CLIP 排序器。",
        "不能把微基准推广成系统收益。",
        "进程启动、序列化和批计算，小批可更慢。",
        "可成批传递绑定后的结构化数据，不能共享凭据。",
        "独立批可并发，须核算启动和内存。",
        R+"aks-l-rust/rust/reference.py#L51-L103", R+"aks-l-rust/rust/pilot.rs#L65-L197"),
}


def catalog(algorithms):
    """Snapshot only host-provided names. Does not create a new permission or adapter."""
    return {name: deepcopy(REGISTRY[name]) for name in algorithms}


if __name__ == "__main__":
    print(json.dumps(REGISTRY, indent=2, ensure_ascii=False))
