# 在 DSH 中配置 VisuReach

[返回插件说明](../README.md) · [English](SETUP.md)

## 选一个版本

| 需求 | 在「插件 → 添加插件」中操作 | 额外准备 |
| --- | --- | --- |
| 本地视频，使用包名安装 | 输入 `dsh-visureach`，安装并立即启用 | EvidenWeft |
| 看网页视频或自动转写 | 解压 [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz)，选中 `package` 目录并启用 | EvidenWeft 和[媒体工具](MEDIA_zh.md) |
| 本地视频，尽量少装依赖 | 输入 <https://github.com/AporiFell/dsh-visureach>，或解压 [0.6.0](https://github.com/AporiFell/dsh-visureach/releases/download/v0.6.0/local-dsh-video-observer-0.6.0.tgz) 选择 `package` | 自带视频分析模块 |

换版本前先停用旧插件，保留原来的配置和文件夹。若解压后只看到 `.tar` 文件，再解压一次，直到能看到 `package/cordis.patch.yml`。

## 准备 Python 和 FFmpeg

在运行 DSH 的电脑上安装 Python 3.12 或更新版本，并准备同一套 [FFmpeg 和 FFprobe](https://ffmpeg.org/download.html)。Windows 用户可以在一个固定的工作文件夹中打开 PowerShell，执行下面的命令。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install numpy opencv-python-headless Pillow
.venv\Scripts\python.exe -c "import cv2, numpy, PIL, sys; print(sys.executable)"
ffmpeg -version
ffprobe -version
```

记下打印出的 `python.exe` 完整路径。最后两条命令都应显示版本号。macOS 或 Linux 用户可把 `python` 换成 `python3`，把 `.venv\Scripts\python.exe` 换成 `.venv/bin/python`。

## 填写插件设置

| 设置 | 填什么 |
| --- | --- |
| `pythonPath` | 上一步打印的路径，例如 `D:/VisuReach/.venv/Scripts/python.exe` |
| `ffmpegPath` | DSH 能找到 FFmpeg 时留空。否则填写程序路径，例如 `D:/ffmpeg/bin/ffmpeg.exe`，同目录应有 `ffprobe.exe` |
| `evidenweftPath` | 仅 0.7 候选版需要。[下载匹配版本](https://github.com/AporiFell/EvidenWeft/archive/323df669bb806984e18c25b3a75756504d646491.zip)并解压，选择打开后能直接看到 `evidenweft_runtime` 和 `p1` 的那一层目录 |

保存并重新加载。其他选项先保留默认值。只有要使用 `requirement_query` 这类高级检索工具时，才需[下载 PrediLoom](https://github.com/AporiFell/PrediLoom/archive/9e212088c930bce2e02d24ef74dbc337ab0a0726.zip)，将 `prediloomPath` 指向包含 `prediloom` 的目录。

## 检查是否成功

在 DSH 里选择能接收图片的模型，把下方路径换成电脑上的短视频。

> 打开 `D:/videos/demo.mp4`，我要确认片头显示了什么。请给我前 3 秒的两张原图和时间。

第一次打开可能需要建立索引。看到两张原图后，就可以继续问细节了。

## 常见问题

| 遇到的情况 | 先做这一步 |
| --- | --- |
| 找不到插件工具 | 确认插件已启用，重新加载后新建会话，问能否调用 `video_open`。 |
| 报错缺少 `cv2` 或 `PIL` | 重新运行上面的导入检查，核对 `pythonPath` 是否与输出完全一致。 |
| 找不到 `evidenweft_runtime` | 检查解压后是否多套了一层文件夹。路径应指向它的上一级。 |
| 能打开视频，但没有图片 | 告诉 AI 具体要核实什么，要求它提取原图，并确认模型支持图片输入。 |
| 粘贴网址后提示文件不存在 | 确认使用 0.7.0-rc.4 或支持网址的后续版本，再[检查下载设置](MEDIA_zh.md)。 |
| 缓存盘空间不足 | 用 `cacheDir` 指定有空间的目录。先保留旧目录，里面可能有观察记录和下载文件。 |

仍有问题时，请在 [Issues](https://github.com/AporiFell/dsh-visureach/issues) 提供插件版本、操作系统、重现步骤和脱敏报错。请勿上传私人画面、登录信息或带签名的链接。
