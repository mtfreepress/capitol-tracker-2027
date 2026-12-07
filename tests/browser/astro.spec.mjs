import { test, expect } from '@playwright/test';
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { PNG } from 'pngjs';
import pixelmatch from 'pixelmatch';

const require = createRequire(import.meta.url);
const { createApp } = require('../../server.cjs');
const { basePath } = require('../../config/site.cjs');
let servers = [], origins = [];

test.beforeAll(async () => {
  const release = JSON.parse(readFileSync('.artifacts/current.json')).releaseId;
  for (const name of ['build-report', 'astro-build-report', 'astro-parity-report']) {
    const report = JSON.parse(readFileSync(`.artifacts/${name}.json`));
    expect(report.status, `Run local build and parity checks first: ${name}`).toBe('succeeded');
    expect(report.releaseId).toBe(release);
  }
  for (const options of [
    { buildPath: resolve('build') },
    { buildPath: resolve('build-astro') },
  ]) {
    const server = await new Promise(resolveServer => {
      const listener = createApp(options).listen(0, '127.0.0.1', () => resolveServer(listener));
    });
    servers.push(server);
    origins.push(`http://127.0.0.1:${server.address().port}`);
  }
});
test.afterAll(async () => {
  await Promise.all(servers.map(server => new Promise(resolveClosed => server.close(resolveClosed))));
  servers = []; origins = [];
});

async function compareScreens(pages, testInfo, state, fullPage = true) {
  const directory = resolve('.artifacts/browser', testInfo.project.name, testInfo.title, state);
  mkdirSync(directory, { recursive: true });
  const images = [];
  for (const [index, page] of pages.entries()) {
    await page.evaluate(() => window.scrollTo(0, 0));
    const layout = await page.locator('h1, h2, h3, main > *, img, main table, main tbody tr, main .note, main button').evaluateAll(elements => elements.map(element => {
      const { x, y, width, height } = element.getBoundingClientRect();
      return { tag: element.tagName, text: element.textContent.slice(0, 80), x, y, width, height };
    }));
    writeFileSync(resolve(directory, index ? 'astro-layout.json' : 'next-layout.json'), JSON.stringify(layout, null, 2));
    const navigation = await page.evaluate(() => {
      const entry = performance.getEntriesByType('navigation')[0];
      return entry && { encodedBodySize: entry.encodedBodySize, responseStart: entry.responseStart, responseEnd: entry.responseEnd,
        domContentLoadedEventEnd: entry.domContentLoadedEventEnd, loadEventEnd: entry.loadEventEnd };
    });
    writeFileSync(resolve(directory, index ? 'astro-navigation.json' : 'next-navigation.json'), JSON.stringify(navigation, null, 2));
    const resources = await page.evaluate(() => performance.getEntriesByType('resource')
      .filter(entry => new URL(entry.name).origin === location.origin)
      .map(({ name, initiatorType, encodedBodySize }) => ({ path: new URL(name).pathname, initiatorType, bytes: encodedBodySize })));
    writeFileSync(resolve(directory, index ? 'astro-resources.json' : 'next-resources.json'), JSON.stringify(resources, null, 2));
    const bytes = await page.screenshot({ fullPage, animations: 'disabled' });
    writeFileSync(resolve(directory, index ? 'astro.png' : 'next.png'), bytes);
    images.push(PNG.sync.read(bytes));
  }
  const [reference, actual] = images;
  expect({ width: actual.width, height: actual.height }, 'Page dimensions').toEqual({ width: reference.width, height: reference.height });
  const diff = new PNG({ width: reference.width, height: reference.height });
  const changed = pixelmatch(reference.data, actual.data, diff.data, reference.width, reference.height, { threshold: 0.1 });
  writeFileSync(resolve(directory, 'diff.png'), PNG.sync.write(diff));
  const ratio = changed / (reference.width * reference.height);
  writeFileSync(resolve(directory, 'comparison.json'), JSON.stringify({ changedPixels: changed, ratio, width: reference.width, height: reference.height }, null, 2));
  expect(ratio, `Visual mismatch; inspect ${directory}`).toBeLessThan(0.001);
}

for (const key of ['hb-2', 'hb-76', 'sb-437']) {
  test(key, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [];
    // Both renderers use the same fallback fonts. No analytics, external PDFs,
    // news pages or other remote requests are allowed during local comparison.
    await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
    const pages = await Promise.all(origins.map(async origin => {
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(error.message));
      page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ERR_FAILED')) errors.push(message.text()); });
      page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
      await page.goto(`${origin}${basePath}/bills/${key}/`, { waitUntil: 'domcontentloaded' });
      await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
      await expect(page.getByText('Loading legislative actions...', { exact: true })).toHaveCount(0);
      await expect(page.locator('main tbody tr').first()).toBeVisible();
      await expect(page.locator('main a[href*="/bill-texts/"]').first()).toBeVisible();
      return page;
    }));
    try {
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      await compareScreens(pages, testInfo, 'initial');
      const majorCounts = await Promise.all(pages.map(page => page.locator('main tbody tr').count()));
      for (const page of pages) await page.getByRole('button', { name: 'See all.', exact: true }).first().click();
      const allCounts = await Promise.all(pages.map(page => page.locator('main tbody tr').count()));
      expect(allCounts[1]).toBe(allCounts[0]);
      expect(allCounts[1]).toBeGreaterThan(majorCounts[1]);
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      for (const page of pages) {
        await page.getByRole('button', { name: 'See fewer', exact: true }).first().click();
        await page.getByRole('button', { name: 'Show full vote breakdown' }).first().click();
        await expect(page.getByRole('button', { name: 'Hide full vote breakdown' }).first()).toBeVisible();
      }
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      for (const page of pages) {
        await page.getByRole('button', { name: 'Hide full vote breakdown' }).first().click();
        await page.getByText('How bills move through the Legislature', { exact: true }).click();
      }
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      for (const page of pages) await page.getByText('How bills move through the Legislature', { exact: true }).click();
      if (key === 'hb-2') {
        for (const page of pages) {
          const card = page.getByText('🖍 Proposed amendments', { exact: true }).locator('..');
          await card.getByRole('link', { name: 'Available here' }).click();
          await expect(page.getByRole('heading', { name: 'Proposed amendments for HB 2' })).toBeVisible();
          const document = page.locator('li a[href*="/amendments/"]').first();
          await expect(document).toBeVisible();
          const response = await context.request.get(new URL(await document.getAttribute('href'), page.url()).href);
          expect(response.status()).toBe(200);
          expect(response.headers()['content-type']).toBe('application/pdf');
        }
        await compareScreens(pages, testInfo, 'documents');
        for (const page of pages) await page.getByRole('button', { name: '×', exact: true }).click();
      }
      // The mixed preview must navigate between migrated route families.
      const sponsor = pages[1].locator('main a[href*="/lawmakers/"]').first();
      await sponsor.click();
      await expect(pages[1]).toHaveURL(/\/lawmakers\//);
      await expect(pages[1].locator('main h1')).toBeVisible();
      expect(errors).toEqual([]);
    } finally {
      await context.close();
    }
  });
}

for (const key of ['Greg-Hertz', 'Terry-Nelson', 'Chris-Pope']) {
  test(`lawmaker-${key}`, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [];
    await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
    try {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ERR_FAILED')) errors.push(message.text()); });
        page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await page.goto(`${origin}${basePath}/lawmakers/${key}/`, { waitUntil: 'networkidle' });
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
        await expect(page.locator('#floor-statistics')).toBeVisible();
        return page;
      }));
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      await compareScreens(pages, testInfo, 'initial');
      if (await pages[0].getByRole('button', { name: 'See all', exact: true }).count()) {
        const initial = await pages[0].locator('main tbody tr').count();
        for (const page of pages) await page.getByRole('button', { name: 'See all', exact: true }).click();
        expect(await pages[1].locator('main tbody tr').count()).toBeGreaterThan(initial);
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        await compareScreens(pages, testInfo, 'expanded');
      }
      if (key === 'Greg-Hertz') {
        for (const page of pages) {
          const document = page.locator('main a[href*="/bill-texts/"]').first();
          const response = await context.request.get(new URL(await document.getAttribute('href'), page.url()).href);
          expect(response.status()).toBe(200);
          expect(response.headers()['content-type']).toBe('application/pdf');
        }
      }
      for (const page of pages) {
        const fewer = page.getByRole('button', { name: 'See fewer', exact: true });
        if (await fewer.count()) await fewer.click();
        await page.getByRole('link', { name: 'Voting stats', exact: true }).click();
        await expect(page.locator('#floor-statistics')).toBeInViewport();
      }
      // Committee/chamber details remain served by the Next fallback.
      const committee = pages[1].locator('main a[href*="/committees/"]').first();
      if (await committee.count()) {
        await committee.click();
        await expect(pages[1]).toHaveURL(/\/committees\//);
      } else {
        await pages[1].locator(`a[href="${basePath}/house"]`).click();
        await expect(pages[1]).toHaveURL(/\/house\/?$/);
      }
      await expect(pages[1].locator('main h1')).toBeVisible();
      expect(errors).toEqual([]);
    } finally {
      await context.close();
    }
  });
}

for (const key of ['house-judiciary', 'senate-public-health-welfare-and-safety', 'senate-ethics', 'joint-appropriations-section-f']) {
  test(`committee-${key}`, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [], dataRequests = [];
    await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
    try {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        page.on('request', request => { if (request.url().includes('/committee-bills/')) dataRequests.push(request.url()); });
        page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await page.goto(`${origin}${basePath}/committees/${key}/`, { waitUntil: 'networkidle' });
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
        return page;
      }));
      expect(dataRequests, 'Full bill lists should load only on expansion').toEqual([]);
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      await compareScreens(pages, testInfo, 'initial');
      // Each nonempty table hydrates independently; expand every truncated category.
      const count = await pages[0].getByRole('button', { name: 'See all', exact: true }).count();
      if (count && key === 'house-judiciary') {
        await context.route('**/committee-bills/*.json', route => route.abort(), { times: 1 });
        await pages[1].getByRole('button', { name: 'See all', exact: true }).first().click();
        await expect(pages[1].getByRole('alert')).toHaveText('Could not load the full bill list. Please try again.');
        await expect(pages[1].getByRole('button', { name: 'See all', exact: true }).first()).toBeEnabled();
      }
      for (let index = 0; index < count; index++) {
        const before = await pages[0].locator('main tbody tr').count();
        for (const page of pages) {
          await page.getByRole('button', { name: 'See all', exact: true }).nth(index).click();
          await expect(page.getByRole('button', { name: 'Loading bills...', exact: true })).toHaveCount(0);
          await expect(page.getByRole('button', { name: 'See fewer', exact: true })).toHaveCount(1);
        }
        expect(await pages[1].locator('main tbody tr').count()).toBeGreaterThan(before);
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        if (index === 0) await compareScreens(pages, testInfo, 'expanded');
        for (const page of pages) await page.getByRole('button', { name: 'See fewer', exact: true }).click();
      }
      if (count) expect(dataRequests.length).toBeGreaterThan(0);
      for (const page of pages) {
        await page.getByRole('link', { name: 'voted forward', exact: true }).click();
        await expect(page.locator('#passed')).toBeInViewport();
      }
      const pdf = pages[1].locator('main a[href*="/bill-texts/"]').first();
      if (await pdf.count()) {
        const response = await context.request.get(new URL(await pdf.getAttribute('href'), pages[1].url()).href);
        expect(response.status()).toBe(200);
        expect(response.headers()['content-type']).toBe('application/pdf');
      }
      await pages[1].locator('main a[href*="/lawmakers/"]').first().click();
      await expect(pages[1]).toHaveURL(/\/lawmakers\//);
      await expect(pages[1].locator('main h1')).toBeVisible();
      expect(errors).toEqual([]);
    } finally {
      await context.close();
    }
  });
}

for (const key of ['01-07-2025', '02-03-2025', '04-11-2025']) {
  test(`calendar-${key}`, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [];
    await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
    try {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await page.goto(`${origin}${basePath}/calendar/${key}/`, { waitUntil: 'networkidle' });
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
        return page;
      }));
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      await compareScreens(pages, testInfo, 'initial');
      if (await pages[0].getByRole('button', { name: 'See all', exact: true }).count()) {
        const count = await pages[0].locator('main tbody tr').count();
        for (const page of pages) {
          await page.getByRole('button', { name: 'See all', exact: true }).first().click();
          await expect(page.getByRole('button', { name: 'See fewer', exact: true })).toHaveCount(1);
        }
        expect(await pages[1].locator('main tbody tr').count()).toBeGreaterThan(count);
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        for (const page of pages) await page.getByRole('button', { name: 'See fewer', exact: true }).click();
      }
      for (const page of pages) {
        const month = page.locator('.month-selector h3');
        await month.click();
        await page.locator('.month-dropdown').getByRole('button', { name: 'March 2025', exact: true }).click();
        await expect(month).toHaveText('March 2025');
        await expect(page.locator('.calendar-day.active a').first()).toBeVisible();
        await month.click();
        const originalMonth = { '01': 'January', '02': 'February', '04': 'April' }[key.slice(0, 2)];
        await page.locator('.month-dropdown').getByRole('button', { name: `${originalMonth} 2025`, exact: true }).click();
        await page.locator('a[href="#house-votes"]').click();
        await expect(page).toHaveURL(/#house-votes$/);
        await expect(page.locator('#house-votes')).toBeInViewport();
        await expect(page.getByRole('button', { name: 'Back to top', exact: true })).toBeVisible();
        await page.getByRole('button', { name: 'Back to top', exact: true }).click();
        await expect(page.getByRole('button', { name: 'Back to top', exact: true })).toHaveCount(0);
      }
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      for (const page of pages) {
        await page.getByTitle('Go to Next Legislative Day', { exact: true }).click();
        await expect(page).not.toHaveURL(new RegExp(`/calendar/${key}/`));
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
        await expect(page.locator('main h1')).toBeVisible();
      }
      for (const page of pages) {
        await page.getByTitle('Go to Previous Legislative Day', { exact: true }).click();
        await expect(page).toHaveURL(new RegExp(`/calendar/${key}/?$`));
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
      }
      expect(new URL(pages[1].url()).pathname).toBe(new URL(pages[0].url()).pathname);
      const pdf = pages[1].locator('main a[href*="/bill-texts/"]').first();
      if (await pdf.count()) {
        const response = await context.request.get(new URL(await pdf.getAttribute('href'), pages[1].url()).href);
        expect(response.status()).toBe(200);
        expect(response.headers()['content-type']).toBe('application/pdf');
      }
      expect(errors).toEqual([]);
    } finally { await context.close(); }
  });
}

test('calendar-redirects', async ({ browser }, testInfo) => {
  const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
  await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
  try {
    for (const origin of origins) {
      const page = await context.newPage();
      for (const route of ['calendar/', 'calendar/01-01-2025/']) {
        await page.goto(`${origin}${basePath}/${route}`);
        await expect(page).toHaveURL(new RegExp(`${basePath}/calendar/04-30-2025/?$`));
        await expect(page.locator('main h1')).toContainText('Apr');
      }
      await page.getByTitle('Go to Today', { exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${basePath}/calendar/04-30-2025/?$`));
      await page.close();
    }
  } finally { await context.close(); }
});

test('calendar-no-activity-without-javascript', async ({ browser }, testInfo) => {
  const context = await browser.newContext({ ...testInfo.project.use, javaScriptEnabled: false, timezoneId: 'UTC', locale: 'en-US' });
  await context.route('**/*', route => origins.includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
  try {
    const pages = await Promise.all(origins.map(async origin => {
      const page = await context.newPage();
      await page.goto(`${origin}${basePath}/calendar/01-01-2025/`, { waitUntil: 'networkidle' });
      await expect(page.getByRole('heading', { name: 'Calendar — No Activity', exact: true })).toBeVisible();
      return page;
    }));
    expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
    await compareScreens(pages, testInfo, 'initial');
  } finally { await context.close(); }
});

for (const route of ['/', '/all-bills/', '/house/', '/senate/', '/governor/']) {
  test(`landing-${route === '/' ? 'home' : route.split('/')[1]}`, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [], lookupRequests = [];
    await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
    // Exercise the existing geocoder integration with fixed local responses; no
    // real address or external service is contacted by this test.
    await context.route(/https:\/\/(?:39tcu96a0k\.execute-api\.us-west-2\.amazonaws\.com\/prod|gisservice\.mt\.gov\/arcgis\/rest\/services)\/.*/, request => {
      const url = new URL(request.request().url());
      const body = (url.pathname.endsWith('/geocode') || url.pathname.endsWith('/findAddressCandidates'))
        ? { candidates: url.searchParams.get('SingleLine') === 'No match' ? [] : [{ address: 'Test address, Montana', location: { x: 1, y: 2 } }] }
        : { features: [{ attributes: { District: '1' } }] };
      return request.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
    });
    try {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ERR_FAILED')) errors.push(message.text()); });
        page.on('request', request => { if (request.url().includes('/lookup-data/')) lookupRequests.push(request.url()); });
        page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await page.goto(`${origin}${basePath}${route}`, { waitUntil: 'networkidle' });
        await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
        await expect(page.locator('[data-table-ready="false"]')).toHaveCount(0);
        return page;
      }));
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      // All-bills retains hundreds of populated rows; compare the viewport here
      // while semantics/count checks cover the complete page without huge PNGs.
      await compareScreens(pages, testInfo, 'initial', route !== '/all-bills/');
      if (route === '/') {
        expect(lookupRequests).toEqual([]);
        await context.route('**/lookup-data/*.json', async request => {
          await new Promise(resolve => setTimeout(resolve, 250));
          await request.continue();
        });
        await context.route(`${origins[1]}${basePath}/lookup-data/*.json`, request => request.abort(), { times: 1 });
        for (const page of pages) await page.getByRole('textbox').nth(0).fill('HB 2');
        await expect(pages[1].getByRole('alert')).toContainText('Search is temporarily unavailable.');
        await pages[1].getByRole('button', { name: 'Try again', exact: true }).click();
        // Change the query while the retry is pending. Its older results must
        // never replace the latest query after the shared index request resolves.
        for (const page of pages) await page.getByRole('textbox').nth(0).fill('HB 76');
        for (const page of pages) await expect(page.getByRole('link', { name: 'HB 76:', exact: true })).toBeVisible();
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        for (const page of pages) {
          await page.getByRole('textbox').nth(1).fill('General Appropriations Act');
          await expect(page.getByRole('textbox').nth(0)).toHaveValue('');
          await expect(page.getByRole('link', { name: 'HB 2:', exact: true })).toBeVisible();
          await page.getByRole('textbox').nth(2).fill('Hertz');
          await expect(page.getByRole('link', { name: /Greg Hertz/ })).toBeVisible();
          await page.getByRole('textbox').nth(3).fill('Test address');
          await page.getByRole('button', { name: 'Look up', exact: true }).click();
          await expect(page.getByText('Districts for Test address, Montana', { exact: true })).toBeVisible();
          await expect(page.getByRole('link', { name: /Neil Duram/ })).toBeVisible();
          await expect(page.getByRole('link', { name: /Mike Cuffe/ })).toBeVisible();
        }
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        await compareScreens(pages, testInfo, 'search-results');
        const lawmakerIndex = await pages[1].locator('[data-lookup-url]').nth(1).getAttribute('data-lookup-url');
        expect(lookupRequests.filter(url => new URL(url).pathname === lawmakerIndex)).toHaveLength(1);
        for (const page of pages) {
          await page.getByRole('textbox').nth(3).fill('No match');
          await page.getByRole('button', { name: 'Look up', exact: true }).click();
          await expect(page.getByText('Address search failed', { exact: true })).toBeVisible();
          await page.getByRole('textbox').nth(1).fill('zzznomatchingbill');
          await page.getByRole('textbox').nth(2).fill('zzznomatchingmember');
          await expect(page.getByRole('link', { name: /Greg Hertz/ })).toHaveCount(0);
          await page.getByText('How bills move through the Legislature', { exact: true }).click();
        }
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      } else if (route === '/house/' || route === '/senate/') {
        for (const page of pages) {
          await page.getByRole('button', { name: 'See less', exact: true }).click();
          await expect(page.getByRole('button', { name: 'See full roster', exact: true })).toBeVisible();
          await page.getByRole('button', { name: 'See full roster', exact: true }).click();
          await page.locator('main thead th').first().click();
        }
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        await compareScreens(pages, testInfo, 'sorted');
        await pages[1].locator('main a[href*="/committees/"]').first().click();
        await expect(pages[1]).toHaveURL(/\/committees\//);
        await expect(pages[1].locator('main h1')).toBeVisible();
      } else {
        const before = await pages[0].locator('main tbody tr').count();
        for (const page of pages) await page.getByRole('button', { name: 'See all', exact: true }).first().click();
        await expect.poll(() => pages[1].locator('main tbody tr').count()).toBeGreaterThan(before);
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        for (const page of pages) await page.getByRole('button', { name: 'See fewer', exact: true }).click();
        await pages[1].locator('main a[href*="/bills/"]').first().click();
        await expect(pages[1]).toHaveURL(/\/bills\//);
        await expect(pages[1].locator('main h1')).toBeVisible();
      }
      expect(errors).toEqual([]);
    } finally { await context.close(); }
  });
}

test('all-bills-data-failure-and-early-interaction', async ({ browser }, testInfo) => {
  const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
  await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
  const urls = [...readFileSync('build-astro/all-bills/index.html', 'utf8').matchAll(/data-bills-url="([^"]+)"/g)].map(match => match[1]);
  const houseUrl = urls[1];
  await context.route(`${origins[1]}${houseUrl}`, request => request.abort(), { times: 1 });
  try {
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(`${origins[1]}${basePath}/all-bills/`, { waitUntil: 'networkidle' });
    const container = page.locator(`[data-bills-url="${houseUrl}"]`);
    await expect(container.getByRole('alert')).toContainText('Could not load the bill list.');
    expect(await container.locator('tbody tr').count()).toBe(100);
    await container.getByRole('button', { name: 'See all', exact: true }).click();
    await container.getByRole('button', { name: 'Try again', exact: true }).click();
    await expect(container.getByRole('button', { name: 'See fewer', exact: true })).toBeVisible();
    expect(await container.locator('tbody tr').count()).toBeGreaterThan(100);
    await container.getByRole('button', { name: 'See fewer', exact: true }).click();
    expect(await container.locator('tbody tr').count()).toBe(100);
    expect(errors).toEqual([]);
  } finally { await context.close(); }
});

for (const key of ['all-bills-progress', 'bills-with-amendments-proposed', 'bills-with-fiscal-notes', 'bills-with-legal-notes', 'red-tape-relief-bills', 'mtfp-articles']) {
  test(`report-${key}`, async ({ browser }, testInfo) => {
    const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
    const errors = [];
    await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
    try {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ERR_FAILED')) errors.push(message.text()); });
        page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
        await page.goto(`${origin}${basePath}/reports/${key}/`, { waitUntil: 'networkidle' });
        await expect(page.locator('astro-island[ssr], [data-table-ready="false"]')).toHaveCount(0);
        return page;
      }));
      expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
      // Full progress/article reports are intentionally long; check viewport pixels
      // and complete semantics/row inventories instead of generating huge PNGs.
      await compareScreens(pages, testInfo, 'initial', false);
      const count = await pages[0].locator('main tbody tr').count();
      expect(await pages[1].locator('main tbody tr').count()).toBe(count);
      if (await pages[0].getByRole('button', { name: 'See all', exact: true }).count()) {
        for (const page of pages) await page.getByRole('button', { name: 'See all', exact: true }).click();
        await expect.poll(() => pages[1].locator('main tbody tr').count()).toBeGreaterThan(count);
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        for (const page of pages) await page.getByRole('button', { name: 'See fewer', exact: true }).click();
      }
      if (key === 'bills-with-amendments-proposed') {
        for (const page of pages) {
          await page.getByRole('link', { name: '🖍 Proposed amendments', exact: true }).first().click();
          await expect(page.getByRole('heading', { name: /Proposed amendments for/ })).toBeVisible();
          const link = page.locator('li a[href*="/amendments/"]').first();
          const response = await context.request.get(new URL(await link.getAttribute('href'), page.url()).href);
          expect(response.status()).toBe(200);
          expect(response.headers()['content-type']).toBe('application/pdf');
        }
        expect(await pages[1].locator('main').innerText()).toBe(await pages[0].locator('main').innerText());
        await compareScreens(pages, testInfo, 'documents', false);
        for (const page of pages) await page.getByRole('button', { name: '×', exact: true }).click();
      }
      const pdf = pages[1].locator('main a[href*="/fiscal-notes/"], main a[href*="/legal-notes/"]').first();
      if (await pdf.count()) {
        const url = new URL(await pdf.getAttribute('href'), pages[1].url());
        const response = await context.request.get(`${origins[1]}${url.pathname}`);
        expect(response.status()).toBe(200);
        expect(response.headers()['content-type']).toBe('application/pdf');
      }
      const bill = pages[1].locator('main a[href*="/bills/"]').first();
      if (await bill.count()) {
        await bill.click();
        await expect(pages[1]).toHaveURL(/\/bills\//);
        await expect(pages[1].locator('main h1')).toBeVisible();
      }
      expect(errors).toEqual([]);
    } finally { await context.close(); }
  });
}

for (const [kind, keys] of [['bill', ['hb-2', 'hb-76', 'sb-437']], ['lawmaker', ['Greg-Hertz', 'Terry-Nelson', 'Chris-Pope']]]) {
  for (const key of keys) {
    test(`${kind}-card-${key}`, async ({ browser }, testInfo) => {
      const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
      const errors = [];
      await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
      try {
        const pages = await Promise.all(origins.map(async origin => {
          const page = await context.newPage();
          page.on('pageerror', error => errors.push(error.message));
          page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ERR_FAILED')) errors.push(message.text()); });
          page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
          await page.goto(`${origin}${basePath}/${kind}-cards/${key}/`, { waitUntil: 'networkidle' });
          await expect(page.locator('astro-island[ssr]')).toHaveCount(0);
          if (kind === 'bill') await expect(page.getByRole('link', { name: '📃 Bill text', exact: true })).toBeVisible();
          return page;
        }));
        expect(await pages[1].locator('body').innerText()).toBe(await pages[0].locator('body').innerText());
        expect(await pages[1].locator('textarea').inputValue()).toBe(await pages[0].locator('textarea').inputValue());
        await expect(pages[1].locator('textarea')).toHaveValue(new RegExp(`${kind}-cards/${key}`));
        expect(await pages[1].locator('#embed').evaluate(element => ({ width: element.offsetWidth, height: element.offsetHeight }))).toEqual({ width: 300, height: kind === 'bill' ? 300 : 450 });
        await compareScreens(pages, testInfo, 'initial');
        if (kind === 'bill') {
          const link = pages[1].getByRole('link', { name: '📃 Bill text', exact: true });
          const url = new URL(await link.getAttribute('href'), pages[1].url());
          const response = await context.request.get(`${origins[1]}${url.pathname}`);
          expect(response.status()).toBe(200);
          expect(response.headers()['content-type']).toBe('application/pdf');
        } else {
          for (const suffix of ['?embed=true', '#embed']) {
            for (const [index, page] of pages.entries()) {
              await page.goto(`${origins[index]}${basePath}/lawmaker-cards/${key}/${suffix}`, { waitUntil: 'networkidle' });
              await expect(page.locator('textarea')).toHaveCount(0);
              expect(await page.evaluate(() => getComputedStyle(document.body).margin)).toBe('0px');
              await expect(page.locator('body')).toHaveCSS('overflow', 'hidden');
              expect(await page.locator('#embed').evaluate(element => ({ width: element.offsetWidth, height: element.offsetHeight }))).toEqual({ width: 300, height: 450 });
            }
            expect(await pages[1].locator('body').innerText()).toBe(await pages[0].locator('body').innerText());
            await compareScreens(pages, testInfo, suffix.startsWith('?') ? 'query-embed' : 'hash-embed');
          }
          for (const [index, page] of pages.entries()) {
            await page.goto(`${origins[index]}${basePath}/lawmaker-cards/${key}/?embed=false`, { waitUntil: 'networkidle' });
            await expect(page.locator('textarea')).toHaveCount(1);
          }
        }
        expect(errors).toEqual([]);
      } finally { await context.close(); }
    });
  }
}

test('card-in-iframe', async ({ browser }, testInfo) => {
  const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
  await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
  await context.route('**/iframe-test', request => request.fulfill({ contentType: 'text/html', body: '<iframe title="Lawmaker" width="300" height="450" scrolling="no" src="' + basePath + '/lawmaker-cards/Greg-Hertz/?embed=true"></iframe>' }));
  try {
    for (const origin of origins) {
      const page = await context.newPage();
      await page.goto(`${origin}/iframe-test`);
      const frame = page.frameLocator('iframe');
      await expect(frame.locator('#embed')).toBeVisible();
      await expect(frame.locator('textarea')).toHaveCount(0);
      expect(await frame.locator('#embed').evaluate(element => ({ width: element.offsetWidth, height: element.offsetHeight }))).toEqual({ width: 300, height: 450 });
      await page.close();
    }
  } finally { await context.close(); }
});

test('participation-and-errors', async ({ browser }, testInfo) => {
  const context = await browser.newContext({ ...testInfo.project.use, timezoneId: 'UTC', locale: 'en-US' });
  const errors = [];
  await context.route('**/*', request => origins.includes(new URL(request.request().url()).origin) ? request.continue() : request.abort());
  try {
    for (const route of ['/participation/', '/404/', '/404.html', '/_not-found/', '/missing-page/', '/calendar/05-15-2025/']) {
      const pages = await Promise.all(origins.map(async origin => {
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        const response = await page.goto(`${origin}${basePath}${route}`, { waitUntil: 'networkidle' });
        expect(response.status()).toBe(['/missing-page/', '/calendar/05-15-2025/'].includes(route) ? 404 : 200);
        return page;
      }));
      expect(await pages[1].locator('body').innerText()).toBe(await pages[0].locator('body').innerText());
      await compareScreens(pages, testInfo, route.replaceAll('/', '_'));
      await Promise.all(pages.map(page => page.close()));
    }
    expect(errors).toEqual([]);
  } finally { await context.close(); }
});
