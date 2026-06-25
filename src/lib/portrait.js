export const fetchPortraitImage = imageSlug => {
  const basePath = process.env.BASE_PATH || '';
  return `${basePath}/images/portraits/${imageSlug}`;
};
