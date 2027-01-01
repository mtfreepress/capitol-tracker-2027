import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
const { findPreview } = createRequire(import.meta.url)('../../scripts/local-preview.cjs');

function fixture(test) {
  const root = mkdtempSync(path.join(tmpdir(), 'capitol-preview-'));
  const workspace = path.join(root, '.pipeline-cache/runs/test/workspace');
  function write(relative, data) {
    const file = path.join(root, relative);
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(file, typeof data === 'string' ? data : JSON.stringify(data));
  }
  const rel = path.relative(root, workspace);
  write(`${rel}/config/session.json`, { sessionId: 3, sessionYear: 2027 });
  write(`${rel}/.artifacts/current.json`, { releaseId: 'abc' });
  write(`${rel}/.artifacts/astro-build-report.json`, { status: 'succeeded', releaseId: 'abc' });
  write(`${rel}/build-astro/index.html`, '<h1>2027</h1>');
  const report = { status: 'succeeded', workspace, destination: 's3://bucket/capitol-tracker-2027' };
  write('.artifacts/custom-staging-report.json', report);
  try { test({ root, workspace, write, rel, report }); }
  finally { rmSync(root, { recursive: true, force: true }); }
}

describe('local 2027 Astro preview selection', () => {
  it('finds custom report names and preserves the compiled URL prefix', () => fixture(({ root, workspace }) => {
    expect(findPreview(root)).toMatchObject({ workspace, prefix: '/capitol-tracker-2027' });
  }));
  it('only uses staging builds to seed local rebuilds', () => fixture(({ root, write, report, workspace }) => {
    write('.artifacts/custom-staging-report.json', { ...report, destination: 's3://bucket/capitol-tracker-2027-next' });
    expect(findPreview(root)).toBeNull();
    expect(findPreview(root, { forSeed: true })).toMatchObject({ workspace });
    write('.artifacts/local-preview-report.json', report);
    expect(findPreview(root)).toMatchObject({ prefix: '/capitol-tracker-2027' });
  }));
  it('rejects archived sessions, failed runs and mismatched builds', () => fixture(({ root, write, rel, report }) => {
    write(`${rel}/config/session.json`, { sessionId: 2, sessionYear: 2025 });
    expect(findPreview(root)).toBeNull();
    write(`${rel}/config/session.json`, { sessionId: 3, sessionYear: 2027 });
    write('.artifacts/custom-staging-report.json', { ...report, status: 'failed' });
    expect(findPreview(root)).toBeNull();
    write('.artifacts/custom-staging-report.json', report);
    write(`${rel}/.artifacts/astro-build-report.json`, { status: 'succeeded', releaseId: 'old' });
    expect(findPreview(root)).toBeNull();
  }));
  it('keeps production builds with analytics out of the default preview', () => fixture(({ root, write, rel, report }) => {
    write(`${rel}/.artifacts/astro-build-report.json`, { status: 'succeeded', releaseId: 'abc', crawlers: { production: true } });
    expect(findPreview(root)).toBeNull();
    write(`${rel}/.artifacts/astro-build-report.json`, { status: 'succeeded', releaseId: 'abc' });
    write('.artifacts/custom-staging-report.json', { ...report, environment: 'production' });
    expect(findPreview(root)).toBeNull();
  }));
  it('does not launch workspaces outside the repository cache', () => fixture(({ root, write, report }) => {
    write('.artifacts/custom-staging-report.json', { ...report, workspace: path.dirname(root) });
    expect(findPreview(root)).toBeNull();
  }));
});

const { cleanupPlan } = createRequire(import.meta.url)('../../scripts/clean-2025.cjs');
const { execFileSync } = createRequire(import.meta.url)('node:child_process');

describe('legacy local cleanup', () => {
  it('only plans confirmed 2025 artifacts and refuses tracked files', () => fixture(({ root, write }) => {
    execFileSync('git', ['init', '--quiet', root]);
    write('config/session.json', { sessionId: 2, sessionYear: 2025 });
    write('.artifacts/current.json', { releaseId: '1111111111111111' });
    write('.artifacts/releases/1111111111111111/data/collections/bills.json', [{ session: '2' }]);
    write('.documents/owned.txt', 'cached PDF');
    expect(cleanupPlan(root)).toContain('.documents');
    expect(cleanupPlan(root)).not.toContain('.pipeline-cache');
    execFileSync('git', ['add', '.documents/owned.txt'], { cwd: root });
    expect(() => cleanupPlan(root)).toThrow('tracked');
  }));
  it('refuses an unconfirmed root release', () => fixture(({ root, write }) => {
    write('config/session.json', { sessionId: 3, sessionYear: 2027 });
    expect(() => cleanupPlan(root)).toThrow('not the archived 2025');
  }));
});
