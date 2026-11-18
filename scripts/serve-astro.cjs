const path = require('node:path');
const { readFileSync } = require('node:fs');
const { createApp } = require('../server.cjs');
const { basePath } = require('../config/site.cjs');

const artifacts = path.resolve(__dirname, '../.artifacts');
const release = JSON.parse(readFileSync(path.join(artifacts, 'current.json'))).releaseId;
for (const name of ['build-report', 'astro-build-report', 'astro-parity-report']) {
  const report = JSON.parse(readFileSync(path.join(artifacts, `${name}.json`)));
  if (report.status !== 'succeeded' || report.releaseId !== release) {
    throw new Error('Run build:measured, build:astro and astro:parity for the current release before starting the mixed preview.');
  }
}

const app = createApp({
  buildPath: path.resolve(__dirname, '../build-astro'),
});
const port = process.env.PORT || 3001;
app.listen(port, '127.0.0.1', () => {
  console.log(`Local standalone Astro preview: http://127.0.0.1:${port}${basePath}/bills/hb-2/`);
});
