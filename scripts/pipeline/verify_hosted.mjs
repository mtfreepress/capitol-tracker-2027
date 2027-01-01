import { createHash } from 'node:crypto';
import { chromium, expect } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

const origin = 'https://projects.montanafreepress.org';
const prefix = '/capitol-tracker-2027-next';
const output = process.argv[2] || '.artifacts/hosted-browser-report.json';
const report = { origin, prefix, checks: [], pageErrors: [], firstPartyFailures: [], externalFailures: [], escapedRequests: [] };
async function check(name, action) {
  try { const result = await action(); report.checks.push({ name, status: 'succeeded', result }); }
  catch (error) { report.checks.push({ name, status: 'failed', error: error.message }); }
}
const browser = await chromium.launch({ headless: true,
  ...(process.env.CAPITOL_BROWSER_EXECUTABLE ? { executablePath: process.env.CAPITOL_BROWSER_EXECUTABLE } : {}) });
try {
  for (const [name, viewport] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]]) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    page.on('pageerror', error => report.pageErrors.push({ viewport: name, error: error.message }));
    page.on('response', response => {
      const url = new URL(response.url());
      if (response.status() >= 400) {
        (url.origin === origin ? report.firstPartyFailures : report.externalFailures).push({ url: url.href, status: response.status() });
      }
    });
    page.on('request', request => {
      const url = new URL(request.url());
      if (url.origin === origin && !url.pathname.startsWith(prefix + '/')) report.escapedRequests.push(url.href);
    });
    for (const route of ['/', '/all-bills/', '/house/', '/senate/', '/governor/', '/calendar/',
      '/bills/hb-16/', '/lawmakers/Eric-Albus/', "/lawmakers/Natalie-Weeks-O'Neal/", '/committees/house-judiciary/',
      '/bill-cards/hb-16/', '/lawmaker-cards/Eric-Albus/', '/reports/bills-with-fiscal-notes/',
      '/reports/bills-with-amendments-proposed/', '/reports/bills-with-legal-notes/', '/reports/red-tape-relief-bills/',
      '/reports/all-bills-progress/', '/reports/mtfp-articles/', '/participation/']) {
      await check(`${name}: ${route}`, async () => {
        const response = await page.goto(origin + prefix + route, { waitUntil: 'networkidle', timeout: 30000 });
        expect(response.status()).toBe(200);
        expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
        expect((await page.locator('body').innerText()).trim().length).toBeGreaterThan(0);
        expect(await page.locator('script[src*="/_next/"]').count()).toBe(0);
        expect(await page.locator('script[src*="googletagmanager.com"], script[src*="parsely.com"]').count()).toBe(0);
        return { cacheControl: response.headers()['cache-control'] };
      });
    }
    await check(`${name}: search index failure, retry, bill and lawmaker lookup`, async () => {
      await context.route('**/lookup-data/*.json', route => route.abort(), { times: 1 });
      await page.goto(origin + prefix + '/', { waitUntil: 'networkidle' });
      await page.getByRole('textbox').nth(0).fill('HB 16');
      await expect(page.getByRole('alert')).toContainText('Search is temporarily unavailable.');
      await page.getByRole('button', { name: 'Try again', exact: true }).click();
      await expect(page.getByRole('link', { name: 'HB 16:', exact: true })).toBeVisible();
      await page.getByRole('textbox').nth(2).fill('Albus');
      await expect(page.getByRole('link', { name: /Eric Albus/ }).first()).toBeVisible();
    });
    await check(`${name}: live address lookup`, async () => {
      await page.getByRole('textbox').nth(3).fill('1301 E 6th Ave, Helena, MT');
      await page.getByRole('button', { name: 'Look up', exact: true }).click();
      await expect(page.getByText(/^Districts for /)).toBeVisible({ timeout: 20000 });
    });
    await check(`${name}: hosted deferred table data`, async () => {
      await page.goto(origin + prefix + '/all-bills/', { waitUntil: 'networkidle' });
      await expect(page.locator('[data-table-ready="false"]')).toHaveCount(0);
      return { rows: await page.locator('tbody tr').count() };
    });
    await check(`${name}: 2026 election results and holdover Senate seat`, async () => {
      await page.goto(origin + prefix + '/lawmakers/Shannon-Maness/', { waitUntil: 'networkidle' });
      await expect(page.getByRole('heading', { name: 'General election vote, 2026', exact: true })).toBeVisible();
      await expect(page.getByText('(R) SHANNON MANESS', { exact: true })).toBeVisible();
      await expect(page.getByRole('heading', { name: /Party primary vote|Governor vote in district/ })).toHaveCount(0);
      await page.goto(origin + prefix + '/lawmakers/Dave-Fern/', { waitUntil: 'networkidle' });
      await expect(page.getByText('This district had no legislative general-election race in 2026.', { exact: true })).toBeVisible();
      await expect(page.getByText('Ran unopposed', { exact: true })).toHaveCount(0);
      await expect(page.getByRole('heading', { name: /General election vote,/ })).toHaveCount(0);
    });
    await check(`${name}: bill actions and PDF`, async () => {
      await page.goto(origin + prefix + '/bills/hb-16/', { waitUntil: 'networkidle' });
      await expect(page.locator('main tbody tr').first()).toBeVisible();
      const expand = page.getByRole('button', { name: 'See all.', exact: true }).first();
      if (await expand.count()) await expand.click();
      const pdf = page.locator('main a[href*="/bill-texts/"]').first();
      const path = await pdf.getAttribute('href');
      expect(path).toContain(prefix + '/');
      const response = await context.request.get(new URL(path, origin).href);
      expect(response.status()).toBe(200);
      expect((await response.body()).subarray(0, 4).toString()).toBe('%PDF');
      return { pdf: path };
    });
    await check(`${name}: card embeds and official portrait`, async () => {
      await page.goto(origin + prefix + '/lawmaker-cards/Eric-Albus/?embed=true', { waitUntil: 'networkidle' });
      const image = page.locator('img').first();
      expect(await image.getAttribute('src')).toContain('/images/portraits/2027/186-');
      expect(await image.evaluate(element => element.complete && element.naturalWidth > 0)).toBe(true);
      await page.goto(origin + prefix + '/lawmaker-cards/Eric-Albus/#embed', { waitUntil: 'networkidle' });
      return { fonts: await page.evaluate(() => [...document.fonts].map(font => ({ family: font.family, status: font.status }))) };
    });
    await page.screenshot({ path: `.artifacts/hosted-${name}.png` });
    console.log(`Completed hosted ${name} checks`);
    await context.close();
  }
  const context = await browser.newContext();
  for (const path of ['/robots.txt', prefix + '/does-not-exist/', prefix + '/sitemap.xml', prefix + '/sitemap-0.xml']) {
    await check(`HTTP ${path}`, async () => {
      const response = await context.request.get(origin + path);
      if (path === '/robots.txt') {
        expect(response.status()).toBe(200);
        const text = await response.text();
        expect(text).toContain(`Disallow: ${prefix}/`);
        expect(text).not.toContain('Disallow: /\n');
      } else expect(response.status()).toBe(404);
    });
  }
  await check('Published canonical object graph and cache headers', async () => {
    const base = origin + prefix + '/data/';
    const pointerResponse = await context.request.get(base + 'current.json');
    expect(pointerResponse.status()).toBe(200);
    const pointer = await pointerResponse.json();
    expect(pointer.storageVersion).toBe(2);
    expect(pointerResponse.headers()['cache-control']).toContain('must-revalidate');
    expect(pointer.manifest).toBe(`manifests/${pointer.manifestSha256}.json`);
    const manifestResponse = await context.request.get(new URL(pointer.manifest, base).href);
    expect(manifestResponse.status()).toBe(200);
    const raw = await manifestResponse.body();
    expect(createHash('sha256').update(raw).digest('hex')).toBe(pointer.manifestSha256);
    expect(manifestResponse.headers()['cache-control']).toContain('immutable');
    const manifest = JSON.parse(raw.toString());
    expect(manifest.releaseId).toBe(pointer.releaseId);
    // Fetch every unique current object: transport checks include text indexes.
    const unique = [...new Map(Object.values(manifest.files).map(item => [item.object, item])).values()];
    for (let start = 0; start < unique.length; start += 12) {
      await Promise.all(unique.slice(start, start + 12).map(async item => {
        const response = await context.request.get(new URL(item.object, new URL(pointer.manifest, base)).href);
        expect(response.status()).toBe(200);
        const bytes = await response.body();
        expect(bytes.length).toBe(item.bytes);
        expect(createHash('sha256').update(bytes).digest('hex')).toBe(item.sha256);
        expect(response.headers()['cache-control']).toContain('immutable');
      }));
    }
    return { releaseId: pointer.releaseId, logicalFiles: Object.keys(manifest.files).length, uniqueObjects: unique.length };
  });
  await context.close();
} finally {
  await browser.close();
  report.status = report.checks.every(check => check.status === 'succeeded') &&
    [report.pageErrors, report.escapedRequests, report.firstPartyFailures, report.externalFailures].every(items => items.length === 0) ? 'succeeded' : 'failed';
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify(report, null, 2) + '\n');
  console.log(`${report.status}: ${report.checks.length} hosted checks; report ${output}`);
  if (report.status !== 'succeeded') process.exitCode = 1;
}
