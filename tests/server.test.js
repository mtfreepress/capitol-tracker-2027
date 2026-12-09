import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { createRequire } from 'node:module';
import supertest from 'supertest';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';

const { createApp } = createRequire(import.meta.url)('../server.cjs');

describe.each(['/capitol-local', ''])('static preview at %s', prefix => {
  let root, app;
  beforeEach(() => {
    root = mkdtempSync(join(tmpdir(), 'capitol-server-'));
    const write = (relative, body) => {
      const file = join(root, relative);
      mkdirSync(dirname(file), { recursive: true });
      writeFileSync(file, body);
    };
    write('build/index.html', '<h1>Home</h1>');
    write('build/bills/hb-1/index.html', '<h1>HB 1</h1>');
    write('build/404.html', '<h1>Page not found</h1>');
    write('build/_next/data/release/index.json', '{}');
    write('build/_next/static/chunk.js', '// asset');
    write('build/_astro/chunk.hash.js', '// hashed Astro asset');
    write('.documents/bill-texts/HB-1/HB-1.pdf', '%PDF-1.7\nlocal bill');
    write('private.json', 'private fixture');
    write('document-index/index.json', '{"bill-texts":{}}');
    write('document-index/bills-with-amendments.txt', 'HB 1');
    write('document-index/private.json', 'private fixture');
    app = createApp({ prefix, buildPath: join(root, 'build'), documentsPath: join(root, '.documents'), documentIndexPath: join(root, 'document-index') });
  });
  afterEach(() => rmSync(root, { recursive: true, force: true }));

  it('serves populated pages and redirects directory URLs', async () => {
    const home = await supertest(app).get(`${prefix}/`);
    expect(home.status).toBe(200);
    expect(home.text).toContain('Home');
    const redirect = await supertest(app).get(`${prefix}/bills/hb-1`);
    expect(redirect.status).toBe(301);
    const bill = await supertest(app).get(`${prefix}/bills/hb-1/`);
    expect(bill.status).toBe(200);
    expect(bill.text).toContain('HB 1');
  });

  it('serves only an explicitly selected release pointer for the live update timestamp', async () => {
    mkdirSync(join(root, '.artifacts'), { recursive: true });
    const pointer = join(root, '.artifacts/current.json');
    writeFileSync(pointer, JSON.stringify({ releaseId: 'abc', generatedAt: '2027-01-01T00:00:00Z' }));
    const preview = createApp({ prefix, buildPath: join(root, 'build'), releasePointerPath: pointer });
    const response = await supertest(preview).get(`${prefix}/data/current.json`);
    expect(response.status).toBe(200);
    expect(response.body.releaseId).toBe('abc');
    expect((await supertest(preview).get(`${prefix}/data/private.json`)).status).toBe(404);
  });

  it('serves only the selected public object graph from private artifacts', async () => {
    const source = join(root, 'private.json');
    writeFileSync(source, '{}');
    const hash = 'a'.repeat(64);
    const publicationFiles = Object.fromEntries(['data/current.json', `data/manifests/${hash}.json`, `data/objects/${hash}.json`].map(key => [key, { source }]));
    const preview = createApp({ prefix, buildPath: join(root, 'build'), publicationFiles });
    const pointer = await supertest(preview).get(`${prefix}/data/current.json`);
    expect(pointer.status).toBe(200);
    expect(pointer.headers['cache-control']).toContain('must-revalidate');
    const object = await supertest(preview).get(`${prefix}/data/objects/${hash}.json`);
    expect(object.status).toBe(200);
    expect(object.headers['cache-control']).toContain('immutable');
    expect((await supertest(preview).get(`${prefix}/data/publication/files.json`)).status).toBe(404);
    expect(() => createApp({ publicationFiles: { 'data/../private.json': { source } } })).toThrow('Invalid public canonical route');
  });

  it.each(['/missing/', '/_next/static/missing.js', '/bill-texts/HB-2/missing.pdf'])('returns a real 404 for %s', async route => {
    const response = await supertest(app).get(`${prefix}${route}`);
    expect(response.status).toBe(404);
    expect(response.text).toContain('Page not found');
    expect(response.headers['cache-control']).toBe('no-store');
  });

  it('serves local PDFs without copying them into the build', async () => {
    const response = await supertest(app).get(`${prefix}/bill-texts/HB-1/HB-1.pdf`);
    expect(response.status).toBe(200);
    expect(response.headers['content-type']).toBe('application/pdf');
    expect(response.body.toString()).toContain('%PDF-1.7');
  });

  it('retains distinct page/data/static cache policies', async () => {
    for (const [route, expected] of [
      ['/', 'public, max-age=0, must-revalidate'],
      ['/_next/data/release/index.json', 'public, max-age=120'],
      ['/_next/static/chunk.js', 'public, max-age=31536000, immutable'],
      ['/_astro/chunk.hash.js', 'public, max-age=31536000, immutable'],
    ]) {
      const response = await supertest(app).get(`${prefix}${route}`);
      expect(response.headers['cache-control']).toBe(expected);
    }
  });

  it('serves only the two separate document indexes', async () => {
    const index = await supertest(app).get(`${prefix}/document-index.json`);
    expect(index.status).toBe(200);
    expect(index.body).toEqual({ 'bill-texts': {} });
    expect(index.headers['cache-control']).toBe('public, max-age=0, must-revalidate');
    expect((await supertest(app).get(`${prefix}/bills-with-amendments.txt`)).text).toBe('HB 1');
    expect((await supertest(app).get(`${prefix}/private.json`)).status).toBe(404);
  });

  it('does not serve files outside the build or document archive', async () => {
    for (const route of ['/../private.json', '/bill-texts/%2e%2e/%2e%2e/private.json']) {
      const response = await supertest(app).get(`${prefix}${route}`);
      expect(response.status).toBe(404);
      expect(response.text).not.toContain('private fixture');
    }
  });

  it('redirects the bare root only when a prefix is configured', async () => {
    const response = await supertest(app).get('/');
    expect(response.status).toBe(prefix ? 302 : 200);
    if (prefix) expect(response.headers.location).toBe(`${prefix}/`);
  });

  it('uses the primary renderer error page when both builds provide one', async () => {
    const pilot = join(root, 'pilot');
    mkdirSync(pilot);
    writeFileSync(join(pilot, '404.html'), '<h1>Astro error</h1>');
    const preview = createApp({ prefix, buildPath: pilot, fallbackBuildPath: join(root, 'build') });
    const response = await supertest(preview).get(`${prefix}/missing/`);
    expect(response.status).toBe(404);
    expect(response.text).toContain('Astro error');
    expect(response.headers['cache-control']).toBe('no-store');
  });

  it('prefers migrated pages and falls back to existing pages, assets and 404s', async () => {
    const pilot = join(root, 'pilot');
    mkdirSync(join(pilot, 'bills/hb-1'), { recursive: true });
    writeFileSync(join(pilot, 'bills/hb-1/index.html'), '<h1>Astro HB 1</h1>');
    const mixed = createApp({ prefix, buildPath: pilot, fallbackBuildPath: join(root, 'build'), documentsPath: join(root, '.documents'), documentIndexPath: join(root, 'document-index') });
    expect((await supertest(mixed).get(`${prefix}/bills/hb-1/`)).text).toContain('Astro HB 1');
    expect((await supertest(mixed).get(`${prefix}/`)).text).toContain('Home');
    expect((await supertest(mixed).get(`${prefix}/_next/static/chunk.js`)).headers['cache-control']).toContain('immutable');
    expect((await supertest(mixed).get(`${prefix}/_next/data/release/index.json`)).headers['cache-control']).toBe('public, max-age=120');
    const missing = await supertest(mixed).get(`${prefix}/missing/`);
    expect(missing.status).toBe(404);
    expect(missing.text).toContain('Page not found');
  });
});
