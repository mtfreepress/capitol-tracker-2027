// Opt-in cleanup of ignored local artifacts; tracked migration fixtures stay in Git.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { findPreview } = require('./local-preview.cjs');
const ROOT = path.resolve(__dirname, '..');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));

function cleanupPlan(root = ROOT) {
  if (!findPreview(root)) throw new Error('Prepare and check a 2027 preview with npm run local:build or local:refresh before cleaning old artifacts.');
  const config = read(path.join(root, 'config/session.json'));
  if (config.sessionId !== 2 || config.sessionYear !== 2025) throw new Error('The root workspace is not the archived 2025 configuration; refusing a legacy cleanup.');
  const releases = path.join(root, '.artifacts/releases');
  const old = new Set();
  for (const id of fs.existsSync(releases) ? fs.readdirSync(releases) : []) {
    if (!/^[a-f0-9]{16}$/.test(id)) continue;
    try {
      const bills = read(path.join(releases, id, 'data/collections/bills.json'));
      if (Array.isArray(bills) && bills.length && bills.every(b => String(b.session) === '2')) old.add(id);
    } catch { /* Unknown release contents must not authorize deletion. */ }
  }
  const current = read(path.join(root, '.artifacts/current.json'));
  if (!old.has(current.releaseId)) throw new Error('The active root release is not confirmed as session 2; refusing a legacy cleanup.');
  const candidates = ['.documents', '.next',
    ...[...old].map(id => `.artifacts/releases/${id}`), '.artifacts/current.json'];
  const state = path.join(root, 'packages/interface/state/sessions');
  if (fs.existsSync(state) && fs.readdirSync(state).every(name => name === '2')) candidates.push('packages/interface/state');
  else candidates.push('packages/interface/state/sessions/2');
  for (const [build, report] of [['build', 'build-report.json'], ['build-astro', 'astro-build-report.json']]) {
    try { if (old.has(read(path.join(root, '.artifacts', report)).releaseId)) candidates.push(build, `.artifacts/${report}`); } catch {}
  }
  try { if (old.has(read(path.join(root, '.artifacts/previous.json')).releaseId)) candidates.push('.artifacts/previous.json'); } catch {}
  // Disposable clean-checkout test copies may contain the old tracked dataset.
  const cache = path.join(root, '.pipeline-cache');
  for (const name of fs.existsSync(cache) ? fs.readdirSync(cache) : []) {
    if (!/^(clean-checkout-|election-clean-)/.test(name)) continue;
    const copy = path.join(cache, name);
    try {
      if (fs.lstatSync(copy).isSymbolicLink() || fs.existsSync(path.join(copy, '.git'))) continue;
      const session = read(path.join(copy, 'config/session.json'));
      if (session.sessionId === 2 && session.sessionYear === 2025) candidates.push(`.pipeline-cache/${name}`);
    } catch {}
  }
  const kept = [];
  for (const relative of candidates) {
    const file = path.join(root, relative);
    if (!fs.existsSync(file)) continue;
    if (execFileSync('git', ['ls-files', '--', relative], { cwd: root, encoding: 'utf8' }).trim()) {
      throw new Error(`Refusing to delete tracked files under ${relative}`);
    }
    kept.push(relative);
  }
  return kept;
}

if (require.main === module) {
  try {
    if (process.argv.slice(2).some(arg => arg !== '--apply')) throw new Error('Use npm run local:clean:2025 [-- --apply].');
    const plan = cleanupPlan();
    console.log('Confirmed legacy 2025 local artifacts:');
    plan.forEach(file => console.log(`  ${file}`));
    if (process.argv.includes('--apply')) {
      for (const relative of plan) fs.rmSync(path.join(ROOT, relative), { recursive: true, force: true });
      for (const kind of ['bill-texts', 'amendments', 'fiscal-notes', 'legal-notes', 'veto-letters']) {
        const link = path.join(ROOT, 'public', kind);
        try {
          if (fs.lstatSync(link).isSymbolicLink() && path.resolve(path.dirname(link), fs.readlinkSync(link)) === path.join(ROOT, '.documents', kind)) fs.unlinkSync(link);
        } catch {}
      }
      console.log('Removed only the listed local artifacts. 2027 previews, raw election archives and tracked files were retained.');
    } else console.log('Dry run only. Add -- --apply to remove these files. Tracked src/data comparison fixtures are not included.');
  } catch (error) { console.error(error.message); process.exitCode = 1; }
}
module.exports = { cleanupPlan };
