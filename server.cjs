const express = require('express');
const path = require('path');
const { readFileSync, existsSync } = require('node:fs');
const port = process.env.PORT || 3000;

const { basePath } = require('./config/site.cjs');
const NEXT_DATA_CACHE_CONTROL = 'public, max-age=120';
const NEXT_STATIC_CACHE_CONTROL = 'public, max-age=31536000, immutable';
const REVALIDATE_CACHE_CONTROL = 'public, max-age=0, must-revalidate';

function currentDocumentIndexPath() {
    const pointer = path.join(__dirname, '.artifacts/current.json');
    if (!existsSync(pointer)) return undefined;
    const { releaseId } = JSON.parse(readFileSync(pointer));
    if (!/^[a-f0-9]{16}$/.test(releaseId)) throw new Error('Invalid current release ID');
    return path.join(__dirname, '.artifacts/releases', releaseId, 'data/documents');
}

function createApp({ buildPath = path.join(__dirname, 'build'), fallbackBuildPath, documentsPath = path.join(__dirname, '.documents'), documentIndexPath = currentDocumentIndexPath(), releasePointerPath, publicationFiles, prefix = basePath } = {}) {
    const app = express();
    const cacheControlForPath = (filePath) => {
        const root = fallbackBuildPath && filePath.startsWith(`${fallbackBuildPath}${path.sep}`) ? fallbackBuildPath : buildPath;
        const relativePath = path.relative(root, filePath).split(path.sep).join('/');
        if (relativePath.startsWith('_next/static/') || relativePath.startsWith('_astro/')) return NEXT_STATIC_CACHE_CONTROL;
        if (relativePath.startsWith('_next/data/') && relativePath.endsWith('.json')) return NEXT_DATA_CACHE_CONTROL;
        if (relativePath.startsWith('bill-actions/') && relativePath.endsWith('.json')) return NEXT_DATA_CACHE_CONTROL;
        if (relativePath.endsWith('.html') || relativePath.endsWith('.txt') || relativePath === 'document-index.json') {
            return REVALIDATE_CACHE_CONTROL;
        }
        return null;
    };

    const staticOptions = {
        setHeaders: (res, filePath) => {
            const cacheControl = cacheControlForPath(filePath);
            if (cacheControl) {
                res.setHeader('Cache-Control', cacheControl);
            }
        },
    };

    // Document indexes are deployed separately and excluded by prebuild. Serve
    // exactly these two release files for local previews, never the whole release.
    if (documentIndexPath) {
        for (const [route, file] of [['document-index.json', 'index.json'], ['bills-with-amendments.txt', 'bills-with-amendments.txt']]) {
            app.get(`${prefix}/${route}`, (req, res, next) => {
                res.set('Cache-Control', REVALIDATE_CACHE_CONTROL);
                res.sendFile(file, { root: documentIndexPath }, error => {
                    if (!error) return;
                    if (error.status === 404) return next();
                    next(error);
                });
            });
        }
    }

    // Serve static files (JS, CSS, etc.)
    if (publicationFiles) {
        for (const [key, item] of Object.entries(publicationFiles)) {
            if (!/^data\/(current\.json|manifests\/[a-f0-9]{64}\.json|objects\/[a-f0-9]{64}\.(json|txt))$/.test(key)) {
                throw new Error('Invalid public canonical route');
            }
            app.get(`${prefix}/${key}`, (req, res, next) => {
                res.set('Cache-Control', key === 'data/current.json' ? REVALIDATE_CACHE_CONTROL : NEXT_STATIC_CACHE_CONTROL);
                res.sendFile(path.basename(item.source), { root: path.dirname(path.resolve(item.source)) }, error => { if (error) next(error); });
            });
        }
    } else if (releasePointerPath) {
        app.get(`${prefix}/data/current.json`, (req, res, next) => {
            res.set('Cache-Control', REVALIDATE_CACHE_CONTROL);
            res.sendFile(path.basename(releasePointerPath), { root: path.dirname(path.resolve(releasePointerPath)) }, error => { if (error) next(error); });
        });
    }
    app.use(prefix || '/', express.static(buildPath, staticOptions));
    if (fallbackBuildPath) app.use(prefix || '/', express.static(fallbackBuildPath, staticOptions));
    for (const kind of ['bill-texts', 'amendments', 'fiscal-notes', 'legal-notes', 'veto-letters']) {
        app.use(`${prefix}/${kind}`, express.static(path.join(documentsPath, kind)));
    }

    if (prefix) app.get('/', (req, res) => res.redirect(`${prefix}/`));

    app.use((req, res, next) => {
        res.status(404).set('Cache-Control', 'no-store');
        const errorRoot = existsSync(path.join(buildPath, '404.html')) ? buildPath : (fallbackBuildPath || buildPath);
        res.sendFile(path.join(errorRoot, '404.html'), (error) => {
            if (!error) return;
            if (res.headersSent) return next(error);
            res.type('text').send('Not found');
        });
    });
    return app;
}

const app = createApp();

// Only start listening when run directly, not when imported for testing
if (require.main === module) {
    app.listen(port, '127.0.0.1', () => {
        console.log(`Server running at http://localhost:${port}${basePath}/`);
    });
}

module.exports = { app, createApp };
