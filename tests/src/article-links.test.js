import { describe, it, expect } from 'vitest';
import { linkArticleTags } from '../../src/lib/article-links';

describe('article tag links', () => {
  it('splits mixed bill tags and resolves joint-resolution abbreviations', () => {
    const [article] = linkArticleTags([{ billTags: ['HB 15. House Bill 266', 'HB 492 HB 252', 'HJ R 24'], lawmakerTags: [] }],
      ['hb-15', 'hb-266', 'hb-492', 'hb-252', 'hj-24'].map(key => ({ key })), []);
    expect(article.billLinks.map(item => item.href)).toEqual(['/bills/hb-15', '/bills/hb-266', '/bills/hb-492', '/bills/hb-252', '/bills/hj-24']);
  });

  it('preserves historical or unmatched tags without inventing routes', () => {
    const [article] = linkArticleTags([{ billTags: ['HB 999', 'Unrecognized tag'], lawmakerTags: ['Current Member', 'Historical Member'] }],
      [], [{ name: 'Current Member', key: 'Current-Member' }]);
    expect(article.billLinks).toEqual([{ label: 'HB 999', href: null }, { label: 'Unrecognized tag', href: null }]);
    expect(article.lawmakerLinks).toEqual([{ label: 'Current Member', href: '/lawmakers/Current-Member' }, { label: 'Historical Member', href: null }]);
  });
});
