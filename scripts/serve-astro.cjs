const path = require('node:path');
const { readFileSync, existsSync } = require('node:fs');
const { createApp } = require('../server.cjs');
const { basePath } = require('../config/site.cjs');

const artifacts = path.resolve(__dirname, '../.artifacts');
const release = JSON.parse(readFileSync(path.join(artifacts, 'current.json'))).releaseId;
for (const name of ['astro-build-report']) {
  const report = JSON.parse(readFileSync(path.join(artifacts, `${name}.json`)));
  if (report.status !== 'succeeded' || report.releaseId !== release) {
    throw new Error('Run build:astro for the current release before starting the standalone preview.');
  }
}

const publicationIndex = path.join(artifacts, 'publication/files.json');
let publicationFiles;
if (existsSync(publicationIndex)) {
  const publication = JSON.parse(readFileSync(publicationIndex));
  if (publication.releaseId === release) publicationFiles = publication.files;
}
const app = createApp({
  publicationFiles,
  buildPath: path.resolve(__dirname, '../build-astro'),
  releasePointerPath: path.join(artifacts, 'current.json'),
});
const port = process.env.PORT || 3001;
app.listen(port, '127.0.0.1', error => {
  if (error) {
    console.error(error.code === 'EADDRINUSE'
      ? `Port ${port} is in use. Stop the existing preview or choose another PORT.`
      : error.message);
    process.exitCode = 1;
    return;
  }
  console.log(`Local standalone Astro preview: http://127.0.0.1:${port}${basePath}/`);
});
