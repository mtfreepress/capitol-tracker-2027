export const articleMetadata = ({ title, url, image }) => JSON.stringify({
  '@context': 'https://schema.org',
  '@type': 'NewsArticle',
  headline: title,
  url,
  image,
  author: [{ '@type': 'Person', name: 'Jacob Olness' }, { '@type': 'Person', name: 'Eric Dietrich' }],
  publisher: { '@type': 'Organization', name: 'Montana Free Press' },
}).replace(/</g, '\\u003c');
