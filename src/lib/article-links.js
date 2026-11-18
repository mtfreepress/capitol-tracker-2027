// Editorial tags can contain multiple bills, historical names, or older abbreviations.
// Only create links backed by a route in the current canonical release.
export function linkArticleTags(articles, bills, lawmakers) {
  const billKeys = new Set(bills.map(bill => bill.key.toLowerCase()));
  const people = new Map(lawmakers.map(person => [person.name, person.key]));
  return articles.map(article => ({
    ...article,
    lawmakerLinks: article.lawmakerTags.map(label => ({
      label, href: people.has(label) ? `/lawmakers/${people.get(label)}` : null,
    })),
    billLinks: article.billTags.flatMap(tag => {
      const normalized = tag
        .replace(/House Joint Resolution/gi, 'HJ').replace(/Senate Joint Resolution/gi, 'SJ')
        .replace(/House Bill/gi, 'HB').replace(/Senate Bill/gi, 'SB')
        .replace(/House Resolution/gi, 'HR').replace(/Senate Resolution/gi, 'SR')
        .replace(/\b([HS]J)\s*R\b/gi, '$1');
      const matches = [...normalized.matchAll(/\b(HB|SB|HJ|SJ|HR|SR)\s*-?\s*(\d+)\b/gi)];
      if (!matches.length) return [{ label: tag, href: null }];
      return matches.map(([, type, number]) => {
        const key = `${type.toLowerCase()}-${Number(number)}`;
        return { label: `${type.toUpperCase()} ${Number(number)}`, href: billKeys.has(key) ? `/bills/${key}` : null };
      });
    }),
  }));
}
