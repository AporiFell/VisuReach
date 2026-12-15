# 第二阶段合成实验入口

只读取本仓库锁定的离线 MCP 插件。脚本在系统临时目录生成测试片、开片、发出观察请求并销毁临时目录。没有任意媒体、外部站点或用户凭据输入。默认使用本地 PocketSphinx 作为独立语音对照，显式 `--simulate` 改用作者给出的假设区间。两者均不代表 Whisper 的识别结果。仅 `download_check.py` 会启动短暂的本机回环 HTTP 服务。

## 运行条件

在干净的研究分支工作树中运行。使用 Linux、Python 3.12、Node 24、FFmpeg 和 ffprobe 7.1.5（含 flite、FFV1）、Tesseract 5.5 含 eng 与 DejaVu Sans Bold。脚本从 PATH 取程序。请将 venv 和缓存放在源码之外。若使用已有环境，确认依赖与 [requirements.txt](requirements.txt) 一致。下例从产品仓根目录开始，邻接算法仓路径可以替换。安装依赖后，测试过程不需要连接互联网。

```sh
set -eu
V=$(pwd)
E=$(cd ../EvidenWeft && pwd)
P="$V/research/visureach-system-evolution/phase-2"
D="$E/docs/research/visureach-system-evolution/phase-2"
T=$(mktemp -d)
python3.12 -m venv "$T/venv"
. "$T/venv/bin/activate"
python -m pip install -r "$P/requirements.txt"
export PYTHONDONTWRITEBYTECODE=1
cd "$P"
python run.py
python -m unittest discover -v
python run.py --detail > "$T/local.jsonl"
python run.py --simulate --detail > "$T/sim.jsonl"
cat "$T/local.jsonl" "$T/sim.jsonl" | python "$D/check_receipts.py"
python "$D/test_mutations.py" < "$T/local.jsonl"
python "$D/test_mutations.py" < "$T/sim.jsonl"
```

`run.py` 每行输出一个场景。先看 `attempts` 的通道和状态，再看 `finding.links` 的证据对。需要核对每一跳时用 `--detail`。短引用只在本次 MCP 会话内有效，退出后不能回灌。不要上传 JSONL。

## 可选只读对照

沿用上述 shell 变量。对照源与运行时的 SHA 都由脚本验证。无须切换当前分支。命令会从两个仓库的 origin 取得指定历史，已有相应提交可省略 fetch。

```sh
git -C "$V" fetch --no-tags origin refs/heads/npm/visureach
git -C "$E" fetch --no-tags origin refs/heads/integration/isi-01-02-candidate
git -C "$V" worktree add --detach "$T/rc5" 9b3a8d97fe67678a9011972bb0f298f8e5470bbf
git -C "$E" worktree add --detach "$T/engine" 323df669bb806984e18c25b3a75756504d646491
python compare.py "$T/rc5" "$T/engine"
python download_check.py "$T/rc5" "$T/engine"
```

- [fixtures.py](fixtures.py) 独立核对生成参数、ffprobe 整数时钟、全顺序解码与原始 RGB、PCM。
- [mcp.py](mcp.py) 校验插件树并以 stdio JSON-RPC 驱动真实入口。[run.py](run.py) 选取线索、回看原图、核验收据和 OCR。
- [contract.py](contract.py) 实现研究记录、同源过滤、半开区间、关联和冲突判定。[test_contract.py](test_contract.py) 与 [test_mcp.py](test_mcp.py) 覆盖契约及入口。
- [compare.py](compare.py) 分开运行 rc.5 真实路由与模拟 Whisper 输出。仅替换识别步骤，保留真实截取、重置时钟及 SRT 解析。
- [download_check.py](download_check.py) 使用真正的 yt-dlp 和只有格式头的空文件。[download_options.mjs](download_options.mjs) 注入本地复制函数检查参数及文件模式，不联网。后者没有证明远端站点提供字幕。

若引擎或时钟与锁定值不符，保留失败，勿改评分口径以消除差异。完整版本边界、观测范围与复核结论见[研究交接](../../../docs/research/visureach-system-evolution/phase-2/handoff.md)。
