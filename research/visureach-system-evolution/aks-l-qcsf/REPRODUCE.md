# 复现与侧车接口

基线 `AporiFell/dsh-visureach@7d474d52592286e81efd7706d07e714dd40fb476` 的独立研究分支，插件 Git tree `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。所有命令在该研究提交的干净克隆根目录执行。需要 Linux x86-64、Python 3.12、Node、FFmpeg/ffprobe（libx264）；本次为 Python 3.12.16、Node 24.24.0、FFmpeg 7.1.6、CPU Xeon Platinum 8573C、无 CUDA。始终用**独立环境**，不要安装到 VisuReach 基础依赖中。

## 1. 准备公开输入

阅读[来源审计与使用限制](AUDIT.md)后，在允许这些研究输入的环境中进行。以下仅准备输入，需要联网；推理、测试、重放不用联网或 API 密钥。所有外部资产保留在仓库之外。

```sh
set -eu
Q=$PWD/research/visureach-system-evolution/aks-l-qcsf
W=$(mktemp -d)
python3.12 -m venv "$W/venv"
. "$W/venv/bin/activate"
python -m pip install torch==2.8.0+cpu --index-url https://download.pytorch.org/whl/cpu
mkdir "$W/sidecar"
cp "$Q"/aks_*.py "$Q/pyproject.toml" "$W/sidecar/"
python -m pip install "$W/sidecar[clip,study]"
git init -q "$W/AKS"
git -C "$W/AKS" fetch --depth=1 https://github.com/ncTimTang/AKS.git b0b8a58fedf1d05d78151e2969cecde60e83721d
git -C "$W/AKS" checkout -q --detach FETCH_HEAD
mkdir "$W/model"
for f in config.json preprocessor_config.json merges.txt tokenizer_config.json special_tokens_map.json tokenizer.json pytorch_model.bin vocab.json; do
  curl -fLSs "https://huggingface.co/openai/clip-vit-base-patch32/resolve/3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268/$f" -o "$W/model/$f"
done
python -c 'from aks_clip import check_assets; import sys; print(check_assets(sys.argv[1]))' "$W/model"
curl -fLSs https://svs.gsfc.nasa.gov/vis/a010000/a010400/a010451/Apollo_11_2_minute_montage_iPod.m4v -o "$W/apollo.m4v"
```

模型文件只接受 [aks_clip.py](aks_clip.py) 中 8 项校验值。权重 605,247,071 B，加载使用本地模式、weights_only，无远程模型代码。实测装载的 decord 0.6.0 轮包元数据仍标 cp36，Python 3.12 的 `pip check` 报平台不支持；实际导入、读帧与两片本次运行通过，不能据此保证跨平台可安装。若当前平台无法装载，请停在受阻状态，不要跳过时钟检查或伪造向量。完全关闭后端时仅安装普通目录（不带 extras）或直接用 Python 标准库运行 `aks_cli.py`，不需要 torch、decord 或模型。

- 受控时间线：[scikit-image 0.25.2 数据说明](https://scikit-image.org/docs/0.25.x/api/skimage.data.html)，Chelsea（Stefan van der Walt）、Coffee（Rachel Michetti）、Camera（Lav Varshney）为 CC0；另使用 NASA Astronaut 和 SpaceX Rocket 公有领域照片作干扰。按 [fixture.py](fixture.py) 固定顺序生成 256 帧 2 fps 的实照拼接及轻微移动，不是自然连续行为或盲测。不同 x264/Pillow 版本可能改变文件摘要；先比对 source_sha256 再谈逐帧复现。
- 动态素材：[NASA SVS #10451](https://svs.gsfc.nasa.gov/10451)，Apollo 11 部分修复实拍集锦（NASA，Lowry Digital 参与修复），iPod 640×360，SHA-256 `196cb0e89b3b3cf5aef62bbb16601fd1e2967cc3231a6b874d01c7f4754827cf`。仅作研究，不附媒体。先按展示序号每 90 帧看一次，独立确定四个保守区间，后运行评分；非逐帧标签、非独立评审。可用 `ffmpeg -i "$W/apollo.m4v" -vf "select='not(mod(n\\,90))',scale=208:-2,tile=5x9" -frames:v 1 "$W/sheet.png"` 核对。

## 2. 离线执行

```sh
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
sh "$Q/reproduce.sh" "$W/AKS" "$W/model" "$W/apollo.m4v" "$W/run"
REQ="$W/run/photo/shared/request.json"
aks-l-probe "$REQ"                         # disabled，未打开源
aks-l-probe "$REQ" --clip-dir "$W/model" --source "$W/run/photo/probe.mp4"
aks-l-probe "$REQ" --clip-dir "$W/model" --source "$W/run/photo/probe.mp4" --section samples --offset 4 --limit 2
```

输出 `$W/run/results.json`，另有逐臂请求、分数、原始索引、提名、分布、私有场与宿主核对记录。测试隔离用新目录，重复执行换目录。比较支持点、选择器交集、余弦最大绝对差、命中位、重放摘要、核源结果；耗时和 RSS 不要求逐位一致。分组对照保持 batch=8、同一模型、相同查询组和目标地址，只将图像编码按查询重做；两次按相反次序比较。自然片原提取与 QCSF 的采样地址不同，不做等效断言。无需重新启动历史基准。

## 3. 研究 API

```python
from aks_l import locate, disclose
from aks_clip import Clip
# req 来自已校验请求；movie、model_dir 由本地受信宿主显式提供，不接收远程路径。
summary, field = locate(req, Clip(movie, req, model_dir))
page = disclose(summary, field, "samples", offset=0, limit=4)
gaps = disclose(summary, field, "unknown_display_runs")
distribution = disclose(summary, field, "distributions")
off, _ = locate(req)
```

- 请求见 [example.json](example.json)。只接受本地已授权、不可变、独立媒体文件；非网络 URL、播放列表、任意附件或不可信多路流的沙箱。sha256 是源字节、stream 是实际流号，time_base 为正整数分子/分母，span 为原始 PTS 半开区间。来源双哈希与解码时钟核验不是并发授权或防 TOCTOU 的替代。多视频流、旋转、尺寸变化、PTS 缺失/重复/倒退、选中点跨解码器相差至少半个 tick 都拒绝。解码器未给出可靠时间映射时不要把序号当时间。
- queries 包含独立 id、object、hypothesis、英文 text。竞争标签由请求指定，不是识别出的跟踪 ID。最多 32 问，超长文本不截断。预算 broad=等时箱上限，local=额外邻点上限，radius_pts=局部半径，per_query=各自提名数，pairs=总读数上限。先核对 (broad+local)×问题数；不足则拒绝，实际支持不会补齐空格。一个箱取首个实际 PTS；局部按各问粗排交错取相邻展示帧，每个种子至多左右各一个，不跨半径。不按低分排除其他时段。候选先按相似度取不同时间邻域，再按分数补足；同分按先后。inspect_span 只建议检查范围，不是事件持续区间。
- score 是未校准余弦。low_below 只标记实测低读数，不改变证据状态。默认响应有源、范围、模型/裁剪、预算、支持计数和每问有界提名。`samples` 精确到展示帧序号、PTS、尺度及各问数值、名次、低分、最高异对象/异假设竞争项与有符号差值；保留竞争双方原始读数。未做时序、关系和冲突测量，均为 null。`unknown_display_runs` 是未测**展示序号**的半开连续段，不代表全段已看过，PTS 之间和裁剪外仍未知。分布为按排好序的样本向下取分位数，不是连续时间概率。
- `disclose` 每次 1–32 行，核对同一请求、模型及私有场摘要；不是鉴权。每次 CLI 启动都会重算，实际交互用同一受信任务内的 Python 对象分页，用完即撤。失败时 CLI 返回 unavailable + unknown、退出码 2，不改动基础观察。未注册任何生产工具。更换或升级用独立 Scorer 实现（时钟、请求摘要、模型身份、逐行真实余弦、结束时复查源），不能直接把 ITM 或 yes logit 冒充余弦；新分数量纲应同步版本化。回退直接移除侧车调用。

历史合成仅作回归，按 [LAB-1 原命令](../aks-l-rust/lab1/README.md) 完成 LAB-0 审计、封存、重放和 checks；另执行 `python "$Q/../aks-l/contract.py" "$W/panel"`，其中 panel 是原命令的同一份封存目录。没有重写 LAB 或降低旧门槛。
