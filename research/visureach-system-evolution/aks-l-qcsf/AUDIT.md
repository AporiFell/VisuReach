# AKS 上游：论文目标、执行路径与复现边界

锁定 [Tang 等，CVPR 2025，原论文 §3、§4.1/4.4、附录 A](https://arxiv.org/abs/2502.21271)（本次 PDF SHA-256 `d68bb12842473e87f5d68fc62b0fa5bc195acadd9dacc2fe139652c0ec70dcd7`）及 [ncTimTang/AKS@b0b8a58](https://github.com/ncTimTang/AKS/tree/b0b8a58fedf1d05d78151e2969cecde60e83721d)。这是关键帧预选，不是让下游模型接受单个终局答案。本文不外推论文 QA 得分。

## 一条问题到底重算什么

[提取器](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/feature_extract.py) 按问题重开 decord CPU 单线程 VideoReader。候选数 = floor(帧数 / floor(平均 fps))，取序号 j × floor(平均 fps)，尾部不足整步丢弃。29.97 fps 会取步长 29，长片不断偏离整秒，VFR 更不能把样本序号当时间；低于 1 fps 时分母为零。duration 读入但不用来纠正采样。对每一问题，每个候选分别预处理、分别跑视觉模型，最后输出分数与序号，非原图核验收据。

| 路径 | 实际逐帧读数 | 多轮可复用的边界 |
|---|---|---|
| BLIP（论文主设定） | LAVIS `blip_image_text_matching/large`，在图像 token 上对问题做跨模态匹配，二分类 softmax 第 1 类（从 0 计） | 相同模型/预处理下的视觉 token 有复用机会；[仓库 itm-e](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/blip_image_text_matching.py#L87-L98) 返的是**融合文本后的 CLS**，不能当作问题无关图像向量复用。 |
| CLIP（本次实跑） | `openai/clip-vit-base-patch32`；投影的文本及图像向量取余弦，不是概率，也不是对候选帧做 softmax | 图像投影与问题无关，可批量编码一次，归一化后乘文本矩阵；查询组各有自己的排名。 |
| SeViLA | `pretrain_flant5xl`，把问题、候选答案和帧可作答性提示一起输入，视觉编码、Q-Former、T5；[首步 yes 的生成分数](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/sevila.py#L776-L832)，不是归一化置信度 | 上游存储脚本明确拒绝此路径；生成得分不可换问复用。自由查询无选项时目标也变了。 |

[存储脚本](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/feature_extract_store.py) 可写出 CLIP 向量，不代表已做多问去重、任务隔离、TTL、版本校验或跨轮命中。本原型不读取外部 pickle，不跨请求共享。

## 论文与实际选择器

论文以固定 M 最大化相关度之和 + λ × 时间覆盖。TOP 偏重相关性；BIN 在时间分箱中选高分；ADA 比较 top-M 均值与总体均值之差，峰明显时保留高分，分散时二分并分配名额。覆盖项是动机，不是代码逐子集精确求解，也不是对每个时刻作了观测。

[真实脚本](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/frame_select.py) 默认 M=64、ratio=1、t1=0.8、t2=−100、最大深度 5。先按 ratio 取整下采样，少于 M 时直接返回。其余在全行做 min-max；每个结点仍取**全局 M** 求均差，严格大于 t1 且标准差大于 t2 时停止分裂，否则按**候选个数**二分直至上限。叶取 floor(M / 2^深度) 个，合并后按时间顺序返回，首个返回不是最高分。注意：

- 平坦分数可能 0/0，子节点门限判据不再可靠；t1/t2 的 CLI 解析类型是 int，不要假设可以直接从 CLI 传小数。
- 论文正文的仅剩一个名额即取峰，不能当作该脚本对任意小预算的保证。预算少于 32 且分到底的叶可取零帧。**本试验不把 M=3 硬塞给上游**；原选择器始终明确用 64，另列原始余弦前三与 QCSF 的三次提名。
- 完整公开 LongVideoBench BLIP 表计 1,337 行，998,227 帧问对，最长 3,573 个候选。默认选择结果仅 **440/1,337 行**与仓库同名表完全相同，其中 361 行候选不足 64；其余 976 行只有 79 行一致。深度 1→6 的一致行数依次 460/440/674/440/440/440。只改深度不足以解释差异。没有擅自替换发布列表、逆向拟合阈值或断定是某一端错误。
- 选择器、两个输入、已发布文件均核对 [SHA 清单](selector.py)；默认输出 SHA-256 `d0393eabeb189a2696165bae8fb616150daac53b1b5992798ed588f829adc38c`。这是选择器重放，**不是**重新用 BLIP 提取，也不是运行 LongVideoBench 问答。

## 实际复现链及权利边界

1. 外置已校验的 `frame_select.py` 由独立进程原样执行。全表重放与两组实拍输入的 CLIP 得分均走此入口。没有把未经许可的上游代码、帧表、权重或媒体放入分支。
2. [外部提取器兼容层](selector.py) 仅在私有临时目录跳过 CLIP 不使用的全局 LAVIS/cv2 导入，并把 decord 的帧显式转为 NumPy 数组。本环境直接转会产生 dtype=object，Pillow 拒绝。CPU、本地锁定模型路径、离线模式；未改查询、步长、逐帧模型或余弦算法。不是完全未修改的提取器。上游对照与独立批量评分后端分别运行，输入/输出摘要见 [results.json](results.json)。
3. 原版 [README](https://github.com/ncTimTang/AKS/blob/b0b8a58fedf1d05d78151e2969cecde60e83721d/README.md) 建议 Python 3.9 + SeViLA/LAVIS 环境，默认 CUDA；本机无 CUDA，未准备该版本环境、BLIP large 或 FLAN-T5-XL 资产。**默认 BLIP 与 SeViLA 完整提取 BLOCKED**，没有用合成颜色、替代权重或付费 API 冒充。没有测 GPU 占用或推断最低显存。
4. 此 AKS 提交树未见仓库 LICENSE；公开可读不等于获准分发。仅作外部研究对照，集成产品前要确认授权。[LAVIS](https://github.com/salesforce/LAVIS/blob/main/LICENSE.txt) 与 [SeViLA](https://github.com/Yui010206/SeViLA) 的代码 BSD-3-Clause、[OpenAI CLIP](https://github.com/openai/CLIP/blob/main/LICENSE) 代码 MIT 均不能代替 AKS 或单个数据/权重许可。锁定的 [CLIP 模型卡](https://huggingface.co/openai/clip-vit-base-patch32/tree/3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268) 未单列权重许可字段，提示英语与非部署研究范围；仅使用英文检索词，不据此批准产品部署。数据来源与安装方式见 [复现](REPRODUCE.md)。
