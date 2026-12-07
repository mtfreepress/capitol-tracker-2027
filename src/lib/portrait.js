export const fetchPortraitImage = imageSlug => {
  const basePath = process.env.BASE_PATH || '';
  return `${basePath}/images/portraits/${imageSlug || '00-placeholder.png'}`;
};
