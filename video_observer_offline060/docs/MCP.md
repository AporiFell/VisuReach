# Connect an MCP client

[Setup](SETUP.md) · [中文](MCP_zh.md)

Skip this page if you have already enabled the plugin in DSH.

1. Prepare Node.js 24, [Python and FFmpeg](SETUP.md). Extract [0.6.0](https://github.com/AporiFell/dsh-visureach/releases/download/v0.6.0/local-dsh-video-observer-0.6.0.tgz) or [0.7.0-rc.4](https://github.com/AporiFell/dsh-visureach/releases/download/v0.7.0-rc.4/dsh-visureach-0.7.0-rc.4.tgz).
2. Save `config.json` with your actual paths. You can omit `evidenweftPath` on 0.6.0.

```json
{
  "pythonPath": "D:/VisuReach/.venv/Scripts/python.exe",
  "ffmpegPath": "D:/ffmpeg/bin/ffmpeg.exe",
  "cacheDir": "D:/VisuReach/cache",
  "evidenweftPath": "D:/VisuReach/EvidenWeft"
}
```

3. Add a **stdio** server in your client. Use `node` as the command. Pass the entry script, configuration file and authorized video directory as separate arguments, in that order.

```powershell
node D:/VisuReach/package/mcp_stdio.js D:/VisuReach/config.json D:/videos
```

Use existing directories. Append additional directories as separate arguments. In a source checkout the entry script is `video_observer_offline060/mcp_stdio.js`.

4. Check that the client lists `video_open`. Open a video inside an authorized directory. If access fails, verify the resolved path, including any symlink targets.

**Downloads are off by default.** Only enable them for trusted clients on builds that support URLs. Add `"allowDownloads": true` and point `downloadDir` to an existing authorized subdirectory such as `D:/videos/downloads`. See [downloads and speech](MEDIA.md).
