# MIE-01 · A0 / A1 复核入口

[验收与交付总表](../A0-A1-ACCEPTANCE.md) · [A0 冻结报告](A0.md) · [FSE 协调请求](COORDINATION.md) · [A1 设计和统计草案](SHADOW.md)

## 不运行产品的检查

在本目录执行。仅解析原始收据、检查已归档文件并复算统计，禁用 Python 优化模式。

```sh
python3 -B summarize.py | cmp - receipts/summary.json
python3 -B verify.py
```

## 仅复刻 A0

使用 Linux、Node 与 FFmpeg 的锁定构建。驱动 Python 3.12.14 需 psutil 7.2.2、Pillow 13.0.0。PRODUCT_PY 指向另一 Python 3.12.14 环境的绝对可执行路径，安装 numpy==2.5.5、opencv-python-headless==5.0.0.93、pillow==13.0.0。EW 指向含 323df669bb806984e18c25b3a75756504d646491 的本地 EvidenWeft 仓库。确切输入见 [environment.json](receipts/environment.json)。主 pilot 脚本原始版本固定在 [69be23c](https://github.com/AporiFell/dsh-visureach/tree/69be23c3d1a44468112354e851845c45ab2c9093/docs/research/mie-01/a0-a1)，随后仅给测试驱动增加单独的并发入口。所有工作目录必须新建，不能复用用户配置。安装只写临时目录，不使用用户 DSH 目录、凭据或外部媒体。

```sh
set -eu
S=$(mktemp -d)
mkdir "$S/host"
cp host-lock/package*.json "$S/host/"
npm ci --prefix "$S/host" --ignore-scripts --no-audit --no-fund
curl -qfsS https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.5.tgz -o "$S/rc5.tgz"
curl -qfsS https://registry.npmjs.org/dsh-visureach/-/dsh-visureach-0.7.0-rc.3.tgz -o "$S/rc3.tgz"
python3 -m pip download --no-deps --only-binary=:all: --dest "$S" yt-dlp==2026.12.12
echo "76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974  $S/yt_dlp-2026.12.12-py3-none-any.whl" | sha256sum -c -
python3 -m pip install --no-index --no-deps --no-compile --target "$S/yt" "$S/yt_dlp-2026.12.12-py3-none-any.whl"
python3 -B baseline.py "$S" "$PRODUCT_PY" "$EW" "$S/pilot"
python3 -B summarize.py "$S/pilot" > "$S/summary.json"
python3 -B checks.py "$S" "$PRODUCT_PY" "$EW" "$S/checks"
python3 -B concurrent.py "$S" "$PRODUCT_PY" "$EW" "$S/parallel"
```

复验前检查输入摘要和设备差异。若锁不一致，另标环境，不能覆盖已存结果。pilot 不保证时间、内存、目录块数或会话引用散列跨次一致。脚本对照第六阶段生成器和独立 RGB 真值，读取当前工作树的第六阶段工具，不用树中的生产插件。checks.py 只向临时 127.0.0.1 服务请求自制内容。任何真实站点、用户媒体、ASR 推理和 A1 都不在此命令中。不同机器若无法恢复软件版本，报告 BLOCKED。
