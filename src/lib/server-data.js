import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

const legacyRoot = path.join(process.cwd(), 'src', 'data');
const artifactsRoot = path.join(process.cwd(), '.artifacts');

const readJson = filePath => JSON.parse(readFileSync(filePath, 'utf8'));

const releaseRoot = () => {
  const pointerPath = path.join(artifactsRoot, 'current.json');
  if (!existsSync(pointerPath)) return null;
  const pointer = readJson(pointerPath);
  return path.join(artifactsRoot, 'releases', pointer.releaseId);
};

const readLegacy = relativePath => readJson(path.join(legacyRoot, relativePath));

const readRelease = (relativePath, fallbackPath) => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, relativePath);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  return readLegacy(fallbackPath);
};

export const getBills = () =>
  readRelease('data/collections/bills.json', 'bills.json');

export const getLawmakers = () =>
  readRelease('data/collections/lawmakers.json', 'lawmakers.json');

export const getCommittees = () =>
  readRelease('data/collections/committees.json', 'committees.json');

export const getCalendar = () =>
  readRelease('data/calendar/index.json', 'calendar-index.json');

export const getCalendarIndex = getCalendar;

export const getBill = key => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, 'data', 'bills', `${key}.json`);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  return getBills().find(item => item.key === key);
};

export const getLawmaker = key => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, 'data', 'lawmakers', `${key}.json`);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  return getLawmakers().find(item => item.key === key);
};

export const getCommittee = key => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, 'data', 'committees', `${key}.json`);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  return getCommittees().find(item => item.key === key);
};

export const getCalendarDay = key => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, 'data', 'calendar', 'days', `${key}.json`);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  return readLegacy('calendar.json').dateMap[key];
};

export const getBillActions = identifier => {
  const billKey = identifier.replace(' ', '-').toLowerCase();
  const bill = getBill(billKey);
  if (Array.isArray(bill.actions)) return bill.actions;
  const normalized = identifier.replace(' ', '-');
  return readLegacy(path.join('bills', `${normalized}-actions.json`));
};
