import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = url => readFile(url, 'utf8')
const root = new URL('../', import.meta.url)
const plugin = new URL('video_observer_offline060/', root)
const manifests = await Promise.all([root, plugin].map(async dir =>
  JSON.parse(await read(new URL('package.json', dir)))))

test('GitHub and folder installs resolve the same VisuReach bundle', async () => {
  const [outer, inner] = manifests
  assert.equal(outer.name, 'dsh-visureach')
  assert.equal(inner.name, outer.name)
  assert.equal(outer.version, inner.version)
  for (const key of ['.', './icon', './locale/*.json']) {
    assert.equal(new URL(outer.exports[key], root).href, new URL(inner.exports[key], plugin).href)
  }
  const patch = new URL(outer.dsh.bundle.patch, root)
  assert.equal(patch.href, new URL(inner.dsh.bundle.patch, plugin).href)
  assert.match(await read(patch), /^\s*name: dsh-visureach\s*$/m)
  assert.equal((await import('dsh-visureach')).name, outer.name)
  assert.equal(typeof (await import('dsh-visureach')).apply, 'function')
})

test('DSH can read the manifest, localized titles and icon', async () => {
  for (const m of manifests) {
    assert.equal(m.exports['./package.json'], './package.json')
    assert.equal(m.icon, m.exports['./icon'])
  }
  assert.match(await read(new URL(import.meta.resolve('dsh-visureach/icon'))), /<svg\b/)
  for (const lang of ['zh', 'en']) {
    const file = import.meta.resolve('dsh-visureach/locale/' + lang + '.json')
    assert.equal(JSON.parse(await read(new URL(file))).meta.title, 'VisuReach')
  }
})

test('the GitHub package includes the integrated runtime and matching metadata', async () => {
  const [outer, inner] = manifests
  assert.equal(outer.repository.url, 'git+https://github.com/AporiFell/VisuReach.git')
  assert.equal(inner.repository.url, outer.repository.url)
  assert.equal(new URL(outer.exports['./ic01'], root).href, new URL(inner.exports['./ic01'], plugin).href)
  for (const file of inner.files) {
    assert.ok(outer.files.includes('video_observer_offline060/' + file), file)
  }
  assert.equal(typeof (await import('dsh-visureach/ic01')).apply, 'function')
  const patch = await read(new URL(inner.dsh.bundle.patch, plugin))
  assert.match(patch, /^\s*ic01: true\s*$/m)
  assert.match(patch, /^\s*frameLimit: 0\s*$/m)
})
