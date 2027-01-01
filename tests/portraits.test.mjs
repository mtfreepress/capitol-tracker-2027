import { test, expect } from 'vitest';
import { matchProfiles } from '../scripts/pipeline/import-portraits.mjs';

const person = { id: 1, firstName: 'Jane', lastName: 'Doe' };
const profile = { ...person, id: 25, lawsId: 1, photo: { url: 'https://www.legmt.gov/wp-content/uploads/person.jpg' } };

test('matches the official legislator ID and ignores other sessions’ people', () => {
  expect(matchProfiles([person], [profile, { lawsId: 2 }]).get(1).url).toBe(profile.photo.url);
});

test('imports only public city and phone fields alongside the portrait', () => {
  const contact = { ...profile, city: ' GREAT FALLS ', phoneNumber: '406-555-0123 ', addressLine: '123 Main' };
  const result = matchProfiles([person], [contact]).get(1);
  expect(result).toMatchObject({ city: 'Great Falls', phone: '406-555-0123' });
  expect(result).not.toHaveProperty('addressLine');
  expect(matchProfiles([person], [profile]).get(1)).toMatchObject({ city: null, phone: null });
});

test('rejects incomplete, conflicting or off-site photos', () => {
  for (const rows of [[], [profile, profile], [{ ...profile, lastName: 'Roe' }],
    [{ ...profile, photo: { url: 'https://example.org/photo.jpg' } }]]) {
    expect(() => matchProfiles([person], rows)).toThrow();
  }
});

test('every catalog entry has the original portrait bytes', async () => {
  const { readFile } = await import('node:fs/promises');
  const { createHash } = await import('node:crypto');
  const catalog = JSON.parse(await readFile('inputs/sessions/2027/portraits.json'));
  expect(catalog.sessionId).toBe(3);
  expect(Object.keys(catalog.people).length).toBeGreaterThan(0);
  for (const [id, entry] of Object.entries(catalog.people)) {
    const bytes = await readFile('public/images/portraits/2027/' + entry.file);
    expect(entry.file.split('.')[0]).toBe(id + '-' + createHash('sha256').update(bytes).digest('hex').slice(0, 12));
  }
});
