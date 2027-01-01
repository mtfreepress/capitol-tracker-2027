// Refresh separately from scheduled builds. Keep the state's original image bytes.
import { createHash } from 'node:crypto';
import { readFile, mkdir, writeFile, rename } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import sharp from 'sharp';

const endpoint = 'https://www.legmt.gov/wp-json/legmt/v1/people/legislators';
const normalize = value => value.trim().toLowerCase();

export function matchProfiles(roster, profiles) {
  const matches = new Map();
  const people = new Map(roster.map(person => [person.id, person]));
  for (const profile of profiles) {
    const person = people.get(profile.lawsId);
    if (!person) continue;
    if (matches.has(person.id) || ['firstName', 'lastName'].some(k =>
      normalize(person[k]) !== normalize(profile[k]))) {
      throw new Error('Ambiguous portrait for legislator ' + person.id);
    }
    const url = new URL(profile.photo.url);
    if (url.origin !== 'https://www.legmt.gov' || !url.pathname.startsWith('/wp-content/uploads/')) {
      throw new Error('Unexpected portrait source ' + url);
    }
    const city = profile.city?.trim() || null;
    matches.set(person.id, {
      firstName: person.firstName, lastName: person.lastName, url: url.href,
      city: city && city === city.toUpperCase()
        ? city.toLowerCase().replace(/\b[a-z]/g, letter => letter.toUpperCase()) : city,
      phone: profile.phoneNumber?.trim() || null,
    });
  }
  if (!roster.length || matches.size !== roster.length) throw new Error('Incomplete portrait coverage');
  return matches;
}

async function request(url) {
  const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(30000) });
  if (!response.ok) throw new Error(url + ' returned ' + response.status);
  return response;
}

async function main(directory) {
  const read = async name => JSON.parse(await readFile(directory + '/' + name + '.json', 'utf8'));
  const { sessionYear, sessionId } = await read('session-metadata');
  const raw = await read('raw/legislators');
  const profiles = await (await request(endpoint)).json();
  const matches = matchProfiles(raw.content ?? raw, profiles.content);
  const queue = [...matches];
  const images = new Map();
  async function download() {
    while (queue.length) {
      const [id, record] = queue.shift();
      const bytes = Buffer.from(await (await request(record.url)).arrayBuffer());
      const image = sharp(bytes, { failOn: 'warning', limitInputPixels: 4000000 });
      const { format, width, height } = await image.metadata();
      if (!['jpeg', 'png'].includes(format) || width < 150 || height < 150) throw new Error(record.url);
      await image.stats();
      const digest = createHash('sha256').update(bytes).digest('hex');
      record.file = id + '-' + digest.slice(0, 12) + (format === 'jpeg' ? '.jpg' : '.png');
      images.set(record.file, bytes);
    }
  }
  await Promise.all(Array.from({ length: 4 }, download));
  const destination = 'public/images/portraits/' + sessionYear;
  await mkdir(destination, { recursive: true });
  for (const [file, bytes] of images) await writeFile(destination + '/' + file, bytes);
  const manifest = 'inputs/sessions/' + sessionYear + '/portraits.json';
  await writeFile(manifest + '.tmp', JSON.stringify({ sessionId, endpoint, people: Object.fromEntries(matches) }, null, 2) + '\n');
  await rename(manifest + '.tmp', manifest);
  console.log('Imported ' + images.size + ' official portraits');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await main(process.argv[2] ?? '.pipeline-cache/session-3/session-inputs');
}
