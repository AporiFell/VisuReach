# FSE 独立技术审查回应 · 2026-12-14

**READY FOR SECOND REVIEW** 仅指材料可复审。独立技术决定仍为 REQUEST_CHANGES，联合签认 0/5。A0 LIMITED PASS，A1 BLOCKED，四层候选运行 0。未授权生产改动、影子路径或下一阶段。[逐条发现、修正、证据、回归、结果和阻塞](REGRESSION-MATRIX.md) · [机器状态与文件摘要](STATUS.json)。

## 依据与变化

核对了 [GitHub 任务原文](https://github.com/AporiFell/dsh-visureach/blob/0671c60fa2dd60ed10b5085593f254bd66580c2f/新建%20文本文档.md)、用户提供的 FSE-FIVE-PROPOSAL-REVIEW-2026-12-14.md 全文（ChatGPT 技术评审，读取文本摘要在状态中）及 [ec85772 送审目录](https://github.com/AporiFell/dsh-visureach/tree/ec85772b0112c6e372e472924148b3c6a992db72/docs/research/mie-01/a0-a1/closure-2026-12-14) 的三份增补、状态和 [SHADOW](../../mie-01/a0-a1/SHADOW.md)。评审和原任务均不构成维护者授权。历史 A1、B1 仅有相关输入或部分检查。本轮所有编号均指新夹具。

四仓 main 和 FSE 分支快照见状态。相对[原跨仓快照](../../mie-01/a0-a1/closure-2026-12-14/FSE-COORDINATION-ADDENDUM.md)，产品 main 新增任务文本。V 的[第五阶段](https://github.com/AporiFell/dsh-visureach/blob/a330f740f03fedf641248209c31a5d778c4c4ef9/docs/research/visureach-system-evolution/phase-5/handoff.md)与[第六阶段](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-6/handoff.md)更新了经典包与按操作加载。其[研究原型](https://github.com/AporiFell/dsh-visureach/blob/b84b161dd1c86af999f07113496a25e23745b98a/docs/research/visureach-system-evolution/phase-6/rfc.md#L44-L46)没有持久化、鉴权、撤销或清理承诺，不能替代 N。W、P、R 的 FSE 仍为原快照，PrediLoom 主线未作为授权依据。GitHub 连接器对四仓分别按 is:issue 和 is:pr 查 updated:>=2026-12-11，各至多 100 条，均返回零。不推断不可见决定。

N 为原 npm dsh-visureach 0.7.0-rc.5，复核留存 tgz SHA256 与锁一致，唯一回退入口。源码对照 9b3a8d97fe67678a9011972bb0f298f8e5470bbf 不证明构建来源。H 为受控 @deepseek-ai/dsh 0.2.2-rc.5 [安装锁](../../mie-01/a0-a1/host-lock/package-lock.json)。W 为 EW 的 [phase2.v1](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/docs/research/visureach-system-evolution/phase-2/evidence.schema.json)，T 为 [EW 时钟](https://github.com/AporiFell/EvidenWeft/blob/323df669bb806984e18c25b3a75756504d646491/evidenweft_runtime/clock.py)。P 为 [PrediLoom 调度建议](https://github.com/AporiFell/PrediLoom/blob/92ba4128f3ffb2a328408923cefff536b4d17df1/docs/research/visureach-system-evolution/phase-4/advisory.md)，R 为 [Archive 来源规则](https://github.com/AporiFell/EvidenWeft-Archive/blob/b5062da5353084a6aa518ad736d2e37ffe4491e5/docs/research/visureach-system-evolution/phase-4/provenance.md)。新隔离实现冻结于 [1963c42](https://github.com/AporiFell/dsh-visureach/tree/1963c4261644ad1b6a929bc6be3f14765fd484ba/docs/research/visureach-system-evolution/review-2026-12-14)。

## 授权边界与决定请求

各行所有角色的有权身份、授权链和批准记录均为 NOT_FOUND。角色仅表明待核职责。评审意见沿用，不在此变更。两宿主需分开回签，返回适用版本、授权范围、实现提交、测试证据、限制与签认人。没有对外发信、提单或 PR。

|提案与独立决定|责任范围及适用版本|已提供|签认状态与缺口|
|---|---|---|---|
|[A](EVIDENCE-CONTRACT-v2.md) ACCEPT_WITH_CONDITIONS|W 校验器、V/N 原图与证据负责人，两宿主票据负责人|v2.draft1 与旧行原字节往返、拒投、根计数|NOT_FOUND，需认可旁表、父语义、身份和兼容域|
|[B](TEMPORAL-CONTRACT-v2.md) ACCEPT_WITH_CONDITIONS|W/T 时钟与 demand、V/N 解码与字幕、两宿主集成负责人|源点等价、全局流号、未知末端与单次偏移|NOT_FOUND，需认可适配拒绝和锚证明|
|[C](HOST-AUTHORITY-CONTRACT.md) REQUEST_CHANGES|N 的 MCP 启动与输出宿主、H 会话与附件权限负责人、V 交付负责人|分宿主责任矩阵、私有管道屏障|BLOCKED，需真实撤销、不可撤回点和读入口证明|
|[D](RESOURCE-LIFECYCLE-CONTRACT.md) REQUEST_CHANGES|N/H 资源、卷和数据负责人，V 写入、唯一清理和恢复、R 归档边界负责人|文件账、预留、硬链接、代次拒绝|BLOCKED，需填实两宿主全部限额、租期、保留、清退责任|
|[E](CANCELLATION-RECOVERY-PROTOCOL.md) REQUEST_CHANGES|N/H 作业监管、V 共享计算与持久化恢复、P 调度边界负责人|三代、跨进程竞争、十处退出与恢复|BLOCKED，需真实租钟、子树、会话连续性与最终提交联合回归|

[计量](A0-METERING-RECONCILIATION.md)只支持受控 Linux 子进程内核计费。首轮混合开销保留。设备读未核。[统计](A1-REVISED-PREREGISTRATION.md)复核原规划 391.0283 h，生成 1008 条条件化端点并演示受限十项。尚缺独立簇、方差、联合功效、主机与经费。A1 不得运行。

## 风险排序与下一步

1. 严重。真实撤销与出队或附件读取不共用仲裁会造成旧票越权，无法承诺召回。
2. 严重。失租、恢复或续接错误可让迟到结果和无权资源重新可见。当前只验证本机合作进程。
3. 高。缺硬预算、卷级占用与失主证明，可能超限或提前清退。设备指标不能从根计数倒推。
4. 高。未签锚与跨版本投影可能错认父、流或覆盖。超出测试域一律拒绝。
5. 中。单根、尾部和资源价格不足以支持候选收益，贸然开展会浪费机时。

下一步仅建议第二位审查者在干净检出离线复核 A/B 两组字节与点集，并就拒投条件形成逐项书面决定。C/D/E 继续等待宿主分别举证。未自动发起任何后续工作。

## 复现与验收

使用本目录、Linux 6.18.64、Python 3.12.14、Pillow 13.0.0、jsonschema 4.26.0、SQLite 3.53.1、FFmpeg/ffprobe 7.1.5 Debian 和支持 4096 B 块计量的临时目录。EW 指含 W、T 两提交的本地 EvidenWeft Git 仓库。检查器会执行上述固定版本的 EW 离线校验和时钟源码，须使用可信检出。新收据内只含合成数据和实验元数据。没有真实媒体、模型、账户或产品运行。

```sh
export EW=/workspace/EvidenWeft
python3 -B verify.py
python3 -B plan.py --csv | sha256sum
python3 -B meter.py
```

检查器复算历史闭合检查、六组确定性输出、schema、行和字节摘要、计数、退出状态、统计清单及文件锁。链接检查只验证本地路径和远端固定 SHA 格式。meter 重跑只核结构、字节和归因关系，数值允许变化，独立报告此次是否支持内核归因。历史软件全量重建不在本次运行范围。不同文件系统、编码器或依赖可能导致逐字节比较失败，应保留差异并重新审查，不覆盖冻结收据。

[首次完整干净检出结果](receipts/verification.json)固定在 [7b7fd4a](https://github.com/AporiFell/dsh-visureach/commit/7b7fd4a3bfb36a31b995762473aa35d4fdadbec3)，检查前后工作区干净。该版 31 个文件摘要、119 个链接、24 个隔离编号、十个退出点、1008 个统计行均核对一致。历史检查器通过 30 项摘要、60 次启动、84 次交付和 18 对 DSH 记录的一致性检查。加入本回执和两个链接后复验应为 32 个摘要与 121 个链接。
