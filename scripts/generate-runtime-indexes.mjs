import { mkdir, mkdtemp, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';

const readJson = async path => JSON.parse(await readFile(path, 'utf8'));
const writeJson = async (path, value) =>
  writeFile(path, `${JSON.stringify(value)}\n`, 'utf8');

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
  const pointer = await readJson('.artifacts/current.json');
  if (!/^[a-f0-9]{16}$/.test(pointer.releaseId)) throw new Error('Invalid current release ID');
  const billsDir = path.join('.artifacts', 'releases', pointer.releaseId, 'data', 'bills');
  const entries = (await readdir(billsDir)).filter(entry => entry.endsWith('.json'));
  if (!entries.length) throw new Error('Current release has no bill details');
  await mkdir('public', { recursive: true });
  const temporary = await mkdtemp(path.join('public', '.bill-actions-'));
  try {
    for (const entry of entries) {
      const bill = await readJson(path.join(billsDir, entry));
      if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(bill.key) || !Array.isArray(bill.actions)) {
        throw new Error(`Invalid release bill detail: ${entry}`);
      }
      await writeJson(path.join(temporary, `${bill.key}.json`), compactActions(bill.actions));
    }
    const outputDir = path.join('public', 'bill-actions');
    await rm(outputDir, { recursive: true, force: true });
    await rename(temporary, outputDir);
    return entries.length;
  } finally {
    await rm(temporary, { recursive: true, force: true });
  }
};

const actionFileCount = await generateBillActions();
console.log(`Generated ${actionFileCount} compact bill action files from the current release`);
