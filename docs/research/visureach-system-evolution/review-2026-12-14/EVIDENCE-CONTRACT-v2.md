# A · 证据契约 v2 草案

2026-12-14。技术方向附条件接受，签认未取得。仅限独立合成验证。旧 [EW schema](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/docs/research/visureach-system-evolution/phase-2/evidence.schema.json#L73-L120) 将单父限于 OCR，旧 ID 含会话字段。[旁表 schema](evidence.schema.json) 与 [检查器](evidence.py) 不修改 phase2.v1。

## 身份规范

1. 版本 mie.evidence.v2.draft1。所有字段必填，拒绝额外字段和重复键。没有自动补值。只有未知 duration 和无裁切 roi 使用 null。整数为无前导零的十进制，零统一为 0。拒绝浮点、布尔和非有限值。时基为正、最简 n/d 字符串，分母 1 也保留。字符串须为 NFC 可打印字符，区分大小写。以 Python 3.12 JSON 的 Unicode 码点键排序、ASCII 转义、无空白逗号和冒号分隔为准，数组保持原序。精确字节向量见[收据](receipts/test_evidence.json)中 canonical_original。
2. 节点 ID = SHA-256(ASCII mie.node.v2 + 单字节 00 + 规范 JSON)，十六进制小写。domain 标识计算隔离域，不授予读取权。source 是已证明的根源标识，revision 是当前表征字节摘要。本夹具以初版摘要为 source。stream 为容器全局号，segment 和 sequence 从 0 计数，源点契约见 [B](TEMPORAL-CONTRACT-v2.md)。原生 ROI 为左上角和宽高，整数像素、右下开。图像尺寸及越界还需上游实体验证。
3. parents 是有序的角色和**父节点 ID**，inputs 同序绑定父输出字节摘要，原图输入仅为 revision。output 绑定实际输出编码字节，OCR 夹具为规范词表数组。更新角色、顺序、输入、输出、源修订、流、时间、映射、ROI、操作、实现版本或参数都改变 ID。禁止把相同像素当作相同来源。实现标签必须在可信注册表绑定具体程序和配置，未核实的实现不得借用旧身份。研究夹具标签不提供此保证。
4. 先按全图核验存在、无环、同域同源同修订、父输入及身份。original 无父，pair 双父，其余一父且同一帧。单独存储观察触发、复查与冲突，可往返，不是计算依赖。授权、有效订阅、票据和最终交付归 [C](HOST-AUTHORITY-CONTRACT.md)，永不从计算 ID 推断。会话终止后不得复用。
5. 对已验证图计唯一节点，原图以源、修订、流、段、源序号、PTS、时基去重。不同修订的帧地址不自动等于独立支持。内容簇由独立登记表裁定，任一缺映射则簇数 UNKNOWN。另按实际不可撤回交付事件计次。A 中传入的事件序列为合成，未作真实交付认证。

## 投影边界

[测试](test_evidence.py)以 A0 公式像素构造两条新行，duration=250 为合成条件。旧 case、audit、plugin_tree 仅满足旧验证器固定常量。先由原版 [check_receipts.py](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/docs/research/visureach-system-evolution/phase-2/check_receipts.py) 检查包络，再绑定原行原始字节、ID、源、锚、已验证图和时钟摘要。仅支持已绑定的 visual / OCR 无损回读。旧字节单独保管，不从新字段重构。投影保留版本、旧 ID、原行 SHA、导入和当前节点、可表示性与拒绝原因。行字节不符直接报完整性错误。无可信导入或不支持通道不能降版。新信息必须留在旁表，禁止以删字段方式转换。

A1–A4 隔离测试覆盖两行逐字节往返并再次通过旧检查器、七种投影拒绝、孤父、跨修订、循环、输入错配和旧票。[向量](receipts/test_evidence.json)中 4 个对象、1 个视觉根、1 个簇，再交付由 1 变 2。派生像素、合成 OCR 及票据模型不证明真实签发、授权或统计独立性。任意旧记录迁移、真实最终交付及 EW/产品签认仍未执行。
