// Local testing uses the same isolated 2027 Astro output as deployment.
const { existsSync, readFileSync, readdirSync, statSync, copyFileSync } = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const { siteBasePath } = require('../config/session-2027.json');
const ROOT = path.resolve(__dirname, '..');
const read = file => JSON.parse(readFileSync(file, 'utf8'));

function findPreview(root = ROOT, { forSeed = false } = {}) {
  const artifacts = path.join(root, '.artifacts');
  if (!existsSync(artifacts)) return null;
  const candidates = [];
  for (const name of readdirSync(artifacts).filter(name => name.endsWith('.json'))) {
    try {
      const reportPath = path.join(artifacts, name);
      const report = read(reportPath);
      const workspace = path.resolve(report.workspace || '');
      const relative = path.relative(path.join(root, '.pipeline-cache', 'runs'), workspace);
      if (report.status !== 'succeeded' || !report.workspace || relative.startsWith('..') || path.isAbsolute(relative)) continue;
      const session = read(path.join(workspace, 'config/session.json'));
      if (session.sessionId !== 3 || session.sessionYear !== 2027) continue;
      const pointer = read(path.join(workspace, '.artifacts/current.json'));
      const build = read(path.join(workspace, '.artifacts/astro-build-report.json'));
      if (build.status !== 'succeeded' || build.releaseId !== pointer.releaseId) continue;
      if (report.environment === 'production' || build.crawlers?.production === true) continue;
      if (!existsSync(path.join(workspace, 'build-astro/index.html'))) continue;
      const destination = new URL(report.destination);
      if (destination.protocol !== 's3:') continue;
      const prefix = destination.pathname.replace(/\/$/, '');
      if (!/^\/[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*$/.test(prefix)) continue;
      // Earlier staging builds can supply cached sources, but their links use a different base path.
      if (!forSeed && prefix !== siteBasePath) continue;
      candidates.push({ workspace, prefix, reportPath, time: statSync(reportPath).mtimeMs });
    } catch { /* Incomplete or unrelated reports are not valid previews. */ }
  }
  return candidates.sort((a, b) => b.time - a.time)[0] || null;
}

function main(args = process.argv.slice(2)) {
  const refresh = args.includes('--refresh');
  const offline = args.includes('--offline');
  if (args.some(arg => !['--refresh', '--offline'].includes(arg)) || (offline && !refresh)) {
    throw new Error('Use npm run dev, npm run local:refresh, or npm run local:build.');
  }
  const current = findPreview(ROOT, { forSeed: refresh });
  if (refresh) {
    if (offline && !current) throw new Error('No prepared 2027 data found. Run npm run local:refresh first.');
    const localPython = path.join(ROOT, '.venv/bin/python');
    const python = existsSync(localPython) ? localPython : 'python3';
    const report = `.artifacts/local-preview-${Date.now()}-${process.pid}.json`;
    const command = ['scripts/pipeline/run.py', '--report', report, '--prefix', siteBasePath.slice(1)];
    if (current) command.push('--seed-state', path.join(current.workspace, 'packages/interface/state'), '--seed-documents', path.join(current.workspace, '.documents'));
    if (offline) command.push('--offline');
    const result = spawnSync(python, command, { cwd: ROOT, stdio: 'inherit' });
    if (result.error) throw result.error;
    if (result.status !== 0) process.exit(result.status || 1);
    copyFileSync(path.join(ROOT, report), path.join(ROOT, '.artifacts/local-preview-report.json'));
    console.log('\n2027 preview prepared. Run npm run dev to open it. No AWS objects were changed.');
    return;
  }
  if (!current) {
    const command = findPreview(ROOT, { forSeed: true }) ? 'local:build' : 'local:refresh';
    throw new Error(`No preview built for ${siteBasePath}/. Run npm run ${command} first.`);
  }
  console.log('Serving the prepared 2027 Astro build. Rebuild source edits with npm run local:build; fetch fresh state data with npm run local:refresh.');
  const result = spawnSync(process.execPath, [path.join(current.workspace, 'scripts/serve-astro.cjs')], {
    cwd: current.workspace, stdio: 'inherit',
    env: { ...process.env, PORT: process.env.PORT || '3000', CAPITOL_BASE_PATH: current.prefix, BASE_PATH: current.prefix, CAPITOL_ASSET_PREFIX: '' },
  });
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 0;
}

if (require.main === module) {
  try { main(); }
  catch (error) { console.error(error.message); process.exitCode = 1; }
}
module.exports = { findPreview };
