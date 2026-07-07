import { existsSync } from 'node:fs';
import { mkdir, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';

const readJson = async path => JSON.parse(await readFile(path, 'utf8'));
const writeJson = async (path, value) =>
  writeFile(path, `${JSON.stringify(value)}\n`, 'utf8');

const getReleaseRoot = async () => {
  try {
    const current = await readJson('.artifacts/current.json');
    const root = path.join('.artifacts', 'releases', current.releaseId);
    return existsSync(root) ? root : null;
  } catch {
    return null;
  }
};

const billActionsFilename = identifier => `${identifier.replace(' ', '-')}-actions.json`;

const compactCount = count => {
  const result = {};
  for (const key of ['Y', 'N', 'A', 'E', 'O']) {
    if (count?.[key]) result[key] = count[key];
  }
  return result;
};

const compactVote = vote => {
  if (!vote) return null;
  const result = {
    count: compactCount(vote.count),
    demCount: compactCount(vote.demCount),
    gopCount: compactCount(vote.gopCount),
    motionPassed: vote.motionPassed,
    votes: (vote.votes || []).map(({ lastName, locale, name, option, party }) => [
      lastName,
      locale,
      name,
      option,
      party,
    ]),
  };
  if (vote.demSupported !== undefined) result.demSupported = vote.demSupported;
  if (vote.gopSupported !== undefined) result.gopSupported = vote.gopSupported;
  if (vote.thresholdRequired && vote.thresholdRequired !== 'simple') {
    result.thresholdRequired = vote.thresholdRequired;
  }
  if (vote.voteUrl) result.voteUrl = vote.voteUrl;
  return result;
};

const compactAction = action => {
  const result = {
    id: action.id,
    date: action.date,
    description: action.description,
  };
  if (action.committee) result.committee = action.committee;
  if (action.committeeHearingTime) result.committeeHearingTime = action.committeeHearingTime;
  if (action.isHighlight) result.isHighlight = true;
  if (action.isMajor) result.isMajor = true;
  if (action.recordings?.length) result.recordings = action.recordings;
  if (action.transcriptUrl) result.transcriptUrl = action.transcriptUrl;
  if (action.vote) result.vote = compactVote(action.vote);
  return result;
};

const compactActions = actions => (actions || []).map(compactAction);

const generateBillActions = async () => {
  const outputDir = path.join('public', 'bill-actions');
  await rm(outputDir, { recursive: true, force: true });
  await mkdir(outputDir, { recursive: true });

  const releaseRoot = await getReleaseRoot();
  let count = 0;

  if (releaseRoot) {
    const billsDir = path.join(releaseRoot, 'data', 'bills');
    const entries = await readdir(billsDir);
    for (const entry of entries) {
      if (!entry.endsWith('.json')) continue;
      const bill = await readJson(path.join(billsDir, entry));
      await writeJson(path.join(outputDir, `${bill.key}.json`), compactActions(bill.actions));
      count += 1;
    }
    return count;
  }

  const bills = await readJson('src/data/bills.json');
  for (const bill of bills) {
    const actionsPath = path.join('src', 'data', 'bills', billActionsFilename(bill.identifier));
    const actions = existsSync(actionsPath) ? await readJson(actionsPath) : [];
    await writeJson(path.join(outputDir, `${bill.key}.json`), compactActions(actions));
    count += 1;
  }

  return count;
};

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

const actionFileCount = await generateBillActions();

console.log(`Generated compact runtime indexes and ${actionFileCount} bill action files`);
