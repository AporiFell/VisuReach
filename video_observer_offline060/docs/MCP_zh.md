# 在 MCP 客户端中使用 VisuReach

[配置指南](SETUP_zh.md) · [English](MCP.md)

已经在 DSH 中启用插件的用户可以跳过本页。

1. 准备 Node.js 24、[Python 和 FFmpeg](SETUP_zh.md)。下载并解压 [0.6.0](https://github.com/AporiFell/dsh-visureach/releases/download/v0.6.0/local-dsh-video-observer-0.6.0.tgz) 或 [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz)。
2. 新建 `config.json`，将示例路径换成实际路径。0.6.0 可省略 `evidenweftPath`。

```json
{
  "pythonPath": "D:/VisuReach/.venv/Scripts/python.exe",
  "ffmpegPath": "D:/ffmpeg/bin/ffmpeg.exe",
  "cacheDir": "D:/VisuReach/cache",
  "evidenweftPath": "D:/VisuReach/EvidenWeft"
}
```

3. 在客户端添加 **stdio** 服务。命令是 `node`，参数依次为入口脚本、配置文件、允许读取的视频目录。命令行等价写法如下。

```powershell
node D:/VisuReach/package/mcp_stdio.js D:/VisuReach/config.json D:/videos
```

目录必须已存在。可以追加多个目录，每个目录单独作为一个参数。使用源码时，入口改为 `video_observer_offline060/mcp_stdio.js`。

4. 连接后检查工具列表里是否有 `video_open`。尝试打开授权目录下的一段视频。若提示越界，检查实际文件路径和符号链接的目标。

**网络下载默认关闭。** 在支持下载的版本中，只向可信客户端开放此功能。要启用，请在配置里加入 `"allowDownloads": true`，并把 `downloadDir` 设为已创建的授权子目录，例如 `D:/videos/downloads`。另见[下载与语音识别](MEDIA_zh.md)。
