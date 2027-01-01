// Read-only browser checks of a local production build. Analytics are intercepted.
import { chromium, expect } from '@playwright/test';
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const runner = JSON.parse(readFileSync('.artifacts/production-preview-run.json'));
if (runner.status !== 'succeeded' || runner.environment !== 'production' || runner.deployed) {
  throw new Error('Prepare a successful production-mode preview without deployment first.');
}
const workspace = runner.workspace;
const build = JSON.parse(readFileSync(path.join(workspace, '.artifacts/astro-build-report.json')));
if (!build.crawlers.production || build.releaseId !== runner.publication.releaseId) throw new Error('Preview build/release mismatch');
const indexing = JSON.parse(readFileSync(path.join(workspace, 'config/session.json'))).allowSearchIndexing === true;
expect(build.crawlers.indexing).toBe(indexing);
const prefix = new URL(runner.destination).pathname;
const port = process.env.CAPITOL_PREVIEW_PORT || '3018';
const origin = `http://127.0.0.1:${port}`;
const report = { status: 'running', prefix, analyticsIntercepted: [], checks: [], pageErrors: [], firstPartyFailures: [] };
const child = spawn(process.execPath, ['scripts/serve-astro.cjs'], {
  cwd: workspace, env: { ...process.env, PORT: port, CAPITOL_BASE_PATH: prefix, BASE_PATH: prefix },
});
child.stderr.pipe(process.stderr);
let browser;
try {
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Local preview did not start')), 10000);
    child.stdout.once('data', () => { clearTimeout(timeout); resolve(); });
    child.once('exit', code => { clearTimeout(timeout); reject(new Error(`Local preview exited: ${code}`)); });
  });
  browser = await chromium.launch({ headless: true,
    ...(process.env.CAPITOL_BROWSER_EXECUTABLE ? { executablePath: process.env.CAPITOL_BROWSER_EXECUTABLE } : {}) });
  for (const [name, viewport] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]]) {
    const context = await browser.newContext({ viewport });
    await context.route(/https:\/\/(?:[^/]*google-analytics\.com|www\.googletagmanager\.com|[^/]*parsely\.com)\/.*/, async route => {
      report.analyticsIntercepted.push(route.request().url());
      await route.fulfill({ status: 200, contentType: 'application/javascript', body: '' });
    });
    const page = await context.newPage();
    page.on('pageerror', error => report.pageErrors.push(error.message));
    page.on('response', response => {
      if (response.url().startsWith(origin) && response.status() >= 400) report.firstPartyFailures.push(response.url());
    });
    for (const route of ['/', '/all-bills/', '/bills/hb-16/', '/lawmakers/Eric-Albus/', '/committees/house-judiciary/', '/calendar/', '/bill-cards/hb-16/']) {
      const response = await page.goto(origin + prefix + route, { waitUntil: 'networkidle' });
      expect(response.status()).toBe(200);
      expect((await page.locator('body').innerText()).trim()).not.toBe('');
      if (route !== '/calendar/' && !route.startsWith('/bill-cards/')) {
        expect(await page.locator('link[rel="canonical"]').getAttribute('href')).toBe('https://projects.montanafreepress.org' + prefix + route);
        expect(await page.locator('script[src*="googletagmanager.com"]').count()).toBe(1);
        expect(await page.locator('script[src*="parsely.com"]').count()).toBe(1);
        expect(await page.locator('meta[name="robots"][content*="noindex"]').count()).toBe(indexing ? 0 : 1);
      } else expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
      report.checks.push(`${name}: ${route}`);
    }
    await page.goto(origin + prefix + '/', { waitUntil: 'networkidle' });
    await page.getByRole('textbox').nth(0).fill('HB 16');
    await expect(page.getByRole('link', { name: 'HB 16:', exact: true })).toBeVisible();
    await page.getByRole('textbox').nth(2).fill('Albus');
    await expect(page.getByRole('link', { name: /Eric Albus/ }).first()).toBeVisible();
    report.checks.push(`${name}: bill/lawmaker search`);
    const pdf = await context.request.get(origin + prefix + '/bill-texts/HB-16/HB-16.pdf');
    expect(pdf.status()).toBe(200);
    expect((await pdf.body()).subarray(0, 4).toString()).toBe('%PDF');
    report.checks.push(`${name}: PDF under production prefix`);
    await page.screenshot({ path: `.artifacts/production-${name}.png` });
    await context.close();
  }
  expect(report.pageErrors).toEqual([]);
  expect(report.firstPartyFailures).toEqual([]);
  report.status = 'succeeded';
} catch (error) {
  report.status = 'failed'; report.error = error.message; process.exitCode = 1;
} finally {
  if (browser) await browser.close();
  child.kill();
  writeFileSync('.artifacts/production-browser-report.json', JSON.stringify(report, null, 2) + '\n');
  console.log(`${report.status}: ${report.checks.length} production preview checks; analytics intercepted`);
}
