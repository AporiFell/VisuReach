// Preserve the previous CLI while using the same raw replay checks as the Python entry point.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
const entry = args.length && !args[0].startsWith('-') ? 'curves03.py' : 'checkpoint03.py';
const path = fileURLToPath(new URL(entry, import.meta.url));
const run = spawnSync(process.env.PYTHON || 'python3', ['-B', path, ...args], { stdio: 'inherit' });
if (run.error) throw run.error;
process.exitCode = run.status ?? 1;
