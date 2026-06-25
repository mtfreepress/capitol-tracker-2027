import { readFile, writeFile } from 'node:fs/promises';

const readJson = async path => JSON.parse(await readFile(path, 'utf8'));
const writeJson = async (path, value) =>
  writeFile(path, `${JSON.stringify(value)}\n`, 'utf8');

const lawmakers = await readJson('src/data/lawmakers.json');
const calendar = await readJson('src/data/calendar.json');

const chamberSummary = chamber => {
  const active = lawmakers.filter(lawmaker => lawmaker.isActive && lawmaker.chamber === chamber);
  return {
    republicans: active.filter(lawmaker => lawmaker.party === 'R').length,
    democrats: active.filter(lawmaker => lawmaker.party === 'D').length,
  };
};

await writeJson('src/data/navigation.json', {
  house: chamberSummary('house'),
  senate: chamberSummary('senate'),
});

await writeJson('src/data/calendar-index.json', {
  dates: calendar.dates.map(day => ({
    key: day.key,
    date: day.date,
    hearings: day.hearings.length ? [1] : [],
    floorDebates: day.floorDebates.length ? [1] : [],
    finalVotes: day.finalVotes.length ? [1] : [],
  })),
  dateKeys: calendar.dateKeys,
  mostRecentActiveDay: calendar.mostRecentActiveDay,
});

console.log('Generated compact runtime indexes');
