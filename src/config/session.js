import session from '../../config/session.json';

// The source session and the site's migration/deployment year can differ.
export const sessionYear = session.sessionYear;
export const siteYear = session.siteYear;
export const legislatureOrdinal = session.legislatureOrdinal;
export const liveHeader = session.liveHeader === true;
export const basePath = process.env.BASE_PATH ?? session.siteBasePath;
export const siteUrl = `https://projects.montanafreepress.org${basePath}`;
export const featureImage = session.featureImage;
