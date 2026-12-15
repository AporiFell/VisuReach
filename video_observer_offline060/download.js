import { mkdir, mkdtemp, copyFile, rm, stat, chmod } from 'node:fs/promises'
import { resolve, join, dirname, isAbsolute } from 'node:path'

export async function downloadVideo(config, args, cache, python, run, signal) {
  if (config.allowDownloads === false) throw new Error('Downloads disabled by operator.')
  const url = new URL(args.path.trim())
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password)
    throw new Error('Expected HTTP(S) URL without credentials.')
  const auth = args.use_cookies === true
  if (auth && !isAbsolute(config.cookiesFile || ''))
    throw new Error('Set cookiesFile to an absolute Netscape cookies.txt path in DSH settings.')
  const root = resolve(config.downloadDir || join(cache, 'downloads'))
  await mkdir(root, {recursive: true})
  const dir = await mkdtemp(join(root, 'video-'))
  const jar = join(dir, 'session.txt')
  const argv = config.ytDlpPath ? [] : ['-m', 'yt_dlp']
  argv.push('--ignore-config', '--no-playlist', '--playlist-items', '1', '--no-progress',
    '--no-simulate', '--print', 'after_move:filepath', '--output', 'source.%(ext)s',
    '--format', 'bv*+ba/b', '--merge-output-format', 'mkv')
  if (config.ffmpegPath) argv.push('--ffmpeg-location', config.ffmpegPath)
  if (config.subtitleLanguages) argv.push('--write-subs', '--sub-langs', config.subtitleLanguages,
    '--embed-subs', '--remux-video', 'mkv')
  try {
    if (auth) {
      await copyFile(config.cookiesFile, jar)
      await chmod(jar, 0o600)
      argv.push('--cookies', jar)
    }
    argv.push('--', url.href)
    // Hosts may provide their interpreter resolver or a fixed Python command.
    const command = config.ytDlpPath || python
    const {stdout} = typeof command === 'function'
      ? await command(argv, signal, dir)
      : await run(command, argv, signal, dir, config.ffmpegPath)
    const path = resolve(dir, stdout.trim().split(/\r?\n/).at(-1))
    if (dirname(path) !== dir || !/^source\.[a-z0-9]+$/i.test(path.slice(dir.length + 1)) || !(await stat(path)).isFile())
      throw new Error('Invalid output')
    return path
  } catch (error) {
    await rm(dir, {recursive: true, force: true})
    if (signal?.aborted) throw new Error('Download cancelled.')
    if (/No module named yt_dlp|ENOENT/.test(error.message))
      throw new Error('Install yt-dlp in the configured Python or check ytDlpPath and cookiesFile.')
    throw new Error('Download failed. Check the URL, permissions, yt-dlp, FFmpeg and subtitle settings. For authorized login-only content configure cookiesFile and use_cookies.')
  } finally {
    if (auth) await rm(jar, {force: true})
  }
}
