import { it, expect } from 'vitest';
import { articleMetadata } from '../../src/lib/metadata';

it('serializes quoted titles without allowing a closing script tag', () => {
  const title = 'A "quoted" bill </script><script>alert(1)</script>';
  const metadata = articleMetadata({ title, url: 'https://example.com/bills/hb-1/', image: '/image.png' });
  expect(metadata).not.toContain('<');
  expect(JSON.parse(metadata).headline).toBe(title);
  expect(JSON.parse(metadata).url).toBe('https://example.com/bills/hb-1/');
});

it('produces deterministic metadata without invented publication dates', () => {
  const input = { title: 'HB 1', url: '/bills/hb-1/', image: '/image.png' };
  expect(articleMetadata(input)).toBe(articleMetadata(input));
  expect(JSON.parse(articleMetadata(input))).not.toHaveProperty('datePublished');
});
