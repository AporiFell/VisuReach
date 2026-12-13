// The injected runner only copies our generated fixture. No network or account data.
import assert from 'node:assert/strict'
import {copyFile, readFile, readdir, stat} from 'node:fs/promises'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'

const [plugin, clip, jar, downloadDir] = process.argv.slice(2)
const {downloadVideo} = await import(pathToFileURL(join(plugin, 'download.js')))
const cookies = await readFile(jar)
assert.equal(cookies.toString(), '# Netscape HTTP Cookie File\n')
for (const enabled of [false, true]) {
  const config = {allowDownloads:true, downloadDir, cookiesFile:jar, subtitleLanguages:'en,zh-Hans'}
  const args = {path:'https://example.invalid/fixture', use_cookies:enabled}
  const result = await downloadVideo(config, args, downloadDir, 'python', async (bin, argv, signal, cwd) => {
    assert.equal(bin, 'python')
    assert.deepEqual(argv.slice(0, 2), ['-m', 'yt_dlp'])
    assert.equal(argv.at(-1), args.path)
    const at = argv.indexOf('--write-subs')
    assert.deepEqual(argv.slice(at, at+6), [
      '--write-subs', '--sub-langs', 'en,zh-Hans', '--embed-subs', '--remux-video', 'mkv',
    ])
    assert.equal(argv.includes('--cookies'), enabled)
    if (enabled) {
      const temporary = argv[argv.indexOf('--cookies') + 1]
      assert.equal(temporary, join(cwd, 'session.txt'))
      assert.deepEqual(await readFile(temporary), cookies)
      assert.equal((await stat(temporary)).mode & 0o777, 0o600)
    }
    await copyFile(clip, join(cwd, 'source.mkv'))
    return {stdout:'source.mkv\n'}
  })
  assert.deepEqual(await readdir(join(result, '..')), ['source.mkv'])
  assert.deepEqual(await readFile(jar), cookies)
}
