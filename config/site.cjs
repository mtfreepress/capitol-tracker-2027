const session = require('./session.json');

const basePath = process.env.CAPITOL_BASE_PATH ?? process.env.BASE_PATH ?? session.siteBasePath;
if (typeof basePath !== 'string' || (basePath !== '' && !/^\/[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*$/.test(basePath))) {
  throw new Error('Site base path must be empty or an absolute path without trailing slash');
}

module.exports = { basePath };
