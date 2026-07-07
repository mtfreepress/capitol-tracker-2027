const express = require('express');
const path = require('path');
const fs = require('fs');
const app = express();
const port = process.env.PORT || 3000;

const basePath = process.env.BASE_PATH || '/capitol-tracker-2027';
const buildPath = path.join(__dirname, 'build');
const NEXT_DATA_CACHE_CONTROL = 'public, max-age=120';
const NEXT_STATIC_CACHE_CONTROL = 'public, max-age=31536000, immutable';
const REVALIDATE_CACHE_CONTROL = 'public, max-age=0, must-revalidate';

const cacheControlForPath = (filePath) => {
    const relativePath = path.relative(buildPath, filePath).split(path.sep).join('/');
    if (relativePath.startsWith('_next/static/')) return NEXT_STATIC_CACHE_CONTROL;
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

// Log requests
app.use((req, res, next) => {
    console.log(`Request URL: ${req.url}`);
    next();
});

// Serve _next assets
app.use(`${basePath}/_next`, express.static(path.join(buildPath, '_next'), staticOptions));

// Serve static files (JS, CSS, etc.)
app.use(basePath, express.static(buildPath, staticOptions));

app.get('/', (req, res) => {
    res.redirect(`${basePath}/`);
});

// Fallback route — Express 5 requires named wildcards (*path instead of *)
app.get(`${basePath}/*path`, (req, res) => {
    // Remove basePath from URL
    const relativePath = req.path.replace(basePath, '') || '/';
    const filePath = path.join(buildPath, relativePath);

    // Try to serve a file directly
    fs.stat(filePath, (err, stats) => {
        if (!err && stats.isFile()) {
            res.sendFile(filePath);
        } else {
            // Fallback to index.html for client-side routing
            res.sendFile(path.join(buildPath, 'index.html'));
        }
    });
});

// Only start listening when run directly, not when imported for testing
if (require.main === module) {
    app.listen(port, () => {
        console.log(`Server running at http://localhost:${port}${basePath}/`);
    });
}

module.exports = { app };
