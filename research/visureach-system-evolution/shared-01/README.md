# Shared execution 01 · 联合执行研究

本目录仅供隔离研究进程使用。QCSF-6 **PARTIAL**。不改宿主插件、EW、默认调度、发布分支或证据权限。仅接收已获授权、不可变的单视频流原件。三个 Video-MME 样本均属已暴露的开发材料，不使用官方问题或答案。

[结果与建议](RESULTS.md) · [逐轮记录与 Pareto 前沿](results/TABLES.md) · [架构](ARCHITECTURE.md) · [检查点](CHECKPOINT.json)

## 基线与入口

- URO-10 `24a6975c97181ae02b1698920dafe00303cb995d` 及其补录 `0775af6a84cf6d64bfac84198ccd11a461c817d8` 提供全量对照、源校验、流式栅格与资源记录。
- DDEE-02 `4a69e54c5678d7d6d53f92ca9e380f5645276cd7` 提供私有时钟、原生捕获、增量根和演化闭包。
- NER-02 `6e9485dae267c17a117e5d5c06e7517c95b62425` 提供精确 SIFT 去重预筛与原生子图封存。
- 显式检出干净的 [EvidenWeft](https://github.com/AporiFell/EvidenWeft/commit/323df669bb806984e18c25b3a75756504d646491)。绑定本仓库 0.6 宿主树 `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。不调用模型 API。

研究宿主使用 [session.py](session.py) 的 `session(path, grant, authorize, lane)` 作为上下文管理器。每次只给 `observe(op, lo, hi, roi=None)` 一个当前请求。单进程串行，一次只持有一个授权，回调由受信宿主提供，禁止把路径、任意代码、原始回执或缓存暴露给模型。支持闭区间整数 PTS 的 R0、R1、R3、R4、E、spatial、amr，整源 dacf、full、gap。独立的 `locate(request, scorer)` 保持 AKS-L 原生半开区间及查询语义。未接入评分器时明确返回 disabled。

## 复现环境

使用 [URO-08 环境](../uro-08/README.md) 和 [三份冻结原片](../uro-10/README.md)。指定私有磁盘目录，运行中不改源文件。运行自然轨迹时按命令逐项串行。工作进程使用 CPU 1–4，监控使用 CPU 0。固定 Python 3.12、OpenCV Python 5.1.0.95、NumPy 2.3.5、Pillow 13、psutil 7.2.2 和单线程数值库。

```bash
umask 077
export Q5_EW=/absolute/clean/EvidenWeft
export MEDIA=/absolute/private/authorized/media
export P=/absolute/private/new-study
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
source env.sh
python -B checks.py -v
python -B ../ner-02/sift.py
python -B ../ddee-01/fixtures.py u4 "$P/control.mkv"
python -B ../ddee-02/check2.py -v "$P/control.mkv"
for case in 298 381 644; do
  python -B bench.py "$MEDIA" "$case" BC > "$P/bc$case.jsonl"
done
for case in 644 298 381; do
  python -B bench.py "$MEDIA" "$case" DE > "$P/de$case.jsonl"
done
python -B bench.py "$MEDIA" 298 A --limit 780 > "$P/a298.jsonl"
for case in 381 644; do
  taskset -c 1-4 python -B reference.py "$MEDIA" "$P/de$case.jsonl" > "$P/ref$case.jsonl"
done
```

`--rounds 1` 在第一轮及其独立核验后停止。主研究的一轮结论使用同一任务实际停点，未给执行器传入轮数。A 仅准入 #298。原版 A 的像素上限 384 MiB，另两个源需要 1.74 GiB 和 16.35 GiB。明确拒绝超限执行，不降采样也不冒充有界整链。

## 光流诊断

Python 绑定无法将带边界的金字塔元组传给 LK。单独用 OpenCV C++ 4.10 测量传入 Mat 向量、复用导数和正反向批量执行，Python 5.1 仍是唯一正式比较路径。只载入本目录受信源码编译出的本机库。本次使用 Debian trixie 的 4.10.0+dfsg-5 头文件，以及系统 libopencv_video.so.410、libopencv_core.so.410、libopencv_imgproc.so.410 运行库。安装对应开发包后可用下方等价命令。

```bash
g++ -O3 -std=c++17 -shared -fPIC flow.cc -o "$P/flow.so" $(pkg-config --cflags --libs opencv4)
taskset -c 1 python -B native.py "$MEDIA" "$P/flow.so" > "$P/native.jsonl"
taskset -c 1 python -B native.py "$MEDIA" "$P/flow.so" --roots all --order combined > "$P/subgraph.jsonl"
taskset -c 1 python -B shadow.py "$MEDIA" "$P/flow.so" "$P/bc298.jsonl" > "$P/shadow.json"
taskset -c 1 python -B native.py "$MEDIA" "$P/flow.so" --roots all --order pyramid >> "$P/subgraph.jsonl"
```

[flow.cc](flow.cc) 的 64 项 FIFO 使用帧序和 LK 窗宽，独立 bank 绑定单一任务、时钟和灰度配方。同一帧不同窗不混用。按原点序前向、由实际新点反向，保留 13×13 见证的每一步反馈。按状态只比有定义的前向误差，逐比特核对全部坐标和双向状态。诊断审计始终向后续算法发出原路径结果。候选在无回退的独立子图中另验完整测量与见证摘要。

## 离线复核

[架构与作用域](ARCHITECTURE.md) 说明为什么扫描、关系、空间、AKS-L 与原图验证需要不同的复用边界。除主矩阵外，使用原版 URO-10 入口单独运行 U6-A 一次，保留独立完整请求记录。首次 B、C 短片实验只记录原图解码进程数，复现入口已加上进程内实际解码帧次读数。数值差异不应通过删改首批记录掩盖。

```bash
# 仅验证已签入数据，不需要原片或模型
python -B checkpoint01.py

# 用新的研究记录在独立副本重建，不覆盖已核验记录
python -B ../uro-10/trials10.py "$MEDIA" --case 298 --work "$P/whole" \
  --out "$P/whole.jsonl" --seconds 660 --arms U6-A
python -B ../uro-10/sanitize10.py "$P/whole.jsonl" > results/full298.jsonl
python -B assemble.py "$P"
python -B tables01.py
python -B checkpoint01.py --write
```

`assemble.py` 检查已完成的原始计量记录并输出机器表和曲线。[控制测试清单](results/controls.json) 记录本次回归，重跑时单独核对并更新。首次封存前还需审核公开范围、资源差异、原生候选和文字结论。复核脚本不会把新的计时自动写成研究结论。计时和资源不要求和历史机器逐值相等。
