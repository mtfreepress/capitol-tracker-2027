import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

const legacyRoot = path.join(process.cwd(), 'src', 'data');
const artifactsRoot = path.join(process.cwd(), '.artifacts');
const strictReleaseReads = process.env.CAPITOL_TRACKER_STRICT_RELEASE === '1';

const readJson = filePath => JSON.parse(readFileSync(filePath, 'utf8'));

const releaseReadError = (relativePath, reason) => new Error(
  `Strict release read failed for ${relativePath}: ${reason}. ` +
  'Run npm run pipeline:update:offline or disable CAPITOL_TRACKER_STRICT_RELEASE.'
);

const releaseRoot = () => {
  const pointerPath = path.join(artifactsRoot, 'current.json');
  if (!existsSync(pointerPath)) {
    if (strictReleaseReads) throw releaseReadError('current.json', 'missing .artifacts/current.json');
    return null;
  }
  const pointer = readJson(pointerPath);
  const root = path.join(artifactsRoot, 'releases', pointer.releaseId);
  if (!existsSync(root)) {
    if (strictReleaseReads) throw releaseReadError(pointer.releaseId, 'current release directory is missing');
    return null;
  }
  return root;
};

const readLegacy = relativePath => readJson(path.join(legacyRoot, relativePath));

const readRelease = (relativePath, fallbackPath) => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, relativePath);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  if (strictReleaseReads) {
    throw releaseReadError(relativePath, 'release file is missing');
  }
  return readLegacy(fallbackPath);
};

const readReleaseDetail = (relativePath, fallback) => {
  const root = releaseRoot();
  const releasePath = root && path.join(root, relativePath);
  if (releasePath && existsSync(releasePath)) return readJson(releasePath);
  if (strictReleaseReads) {
    throw releaseReadError(relativePath, 'release detail file is missing');
  }
  return fallback();
};

export const getReleaseRoot = releaseRoot;

export const getPageData = name =>
  readRelease(`data/pages/${name}.json`, `${name}.json`);

export const getBills = () =>
  readRelease('data/collections/bills.json', 'bills.json');

const BILL_TABLE_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];

const progressStep = (bill, stepName) => (
  Array.isArray(bill.progress)
    ? bill.progress.find(step => step.step === stepName)
    : null
);

export const billTableRow = bill => ({
  key: bill.key,
  title: bill.title,
  identifier: bill.identifier,
  chamber: bill.chamber,
  status: bill.status?.status ?? null,
  explanation: bill.explanation,
  fiscalNoteUrl: bill.fiscalNoteUrl,
  legalNoteUrl: bill.legalNoteUrl,
  numArticles: bill.numArticles,
  sponsor: bill.sponsor
    ? {
        name: bill.sponsor.name,
        party: bill.sponsor.party,
      }
    : null,
  progress: BILL_TABLE_PROGRESS_STEPS.map(stepName => progressStep(bill, stepName)?.status ?? null),
  governorStatusLabel: progressStep(bill, 'governor')?.statusLabel ?? null,
});

export const progressReportRow = bill => ({
  key: bill.key,
  identifier: bill.identifier,
  progress: Array.isArray(bill.progress)
    ? bill.progress.map(({ status, statusLabel, statusDate }) => [
        status,
        statusLabel,
        statusDate,
      ])
    : [],
});

export const lawmakerRosterRow = lawmaker => ({
  key: lawmaker.key,
  name: lawmaker.name,
  party: lawmaker.party,
  district: lawmaker.district,
  locale: lawmaker.locale,
  imageSlug: lawmaker.imageSlug,
});

export const getArticles = () =>
  getPageData('articles');

export const getBillCategories = () =>
  getPageData('bill-categories');

export const getContact = () =>
  getPageData('contact');

export const getGovernor = () =>
  getPageData('governor');

export const getHeader = () =>
  getPageData('header');

export const getHouse = () =>
  getPageData('house');

export const getLawmakers = () =>
  readRelease('data/collections/lawmakers.json', 'lawmakers.json');

export const getCommittees = () =>
  readRelease('data/collections/committees.json', 'committees.json');

export const getNavigation = () =>
  readRelease('data/pages/navigation.json', 'navigation.json');

export const getParticipation = () =>
  getPageData('participation');

export const getProcessAnnotations = () =>
  getPageData('process-annotations');

export const getSenate = () =>
  getPageData('senate');

export const getShellData = () => ({
  contact: getContact(),
  header: getHeader(),
  navigation: getNavigation(),
});

export const withShellData = (props = {}) => ({
  ...props,
  shellData: getShellData(),
});

export const getCalendar = () =>
  readRelease('data/calendar/index.json', 'calendar-index.json');

export const getCalendarIndex = getCalendar;

export const getBill = key => {
  return readReleaseDetail(
    path.join('data', 'bills', `${key}.json`),
    () => getBills().find(item => item.key === key),
  );
};

export const getLawmaker = key => {
  return readReleaseDetail(
    path.join('data', 'lawmakers', `${key}.json`),
    () => getLawmakers().find(item => item.key === key),
  );
};

export const getCommittee = key => {
  return readReleaseDetail(
    path.join('data', 'committees', `${key}.json`),
    () => getCommittees().find(item => item.key === key),
  );
};

export const getCalendarDay = key => {
  return readReleaseDetail(
    path.join('data', 'calendar', 'days', `${key}.json`),
    () => readLegacy('calendar.json').dateMap[key],
  );
};

export const getBillActions = identifier => {
  const billKey = identifier.replace(' ', '-').toLowerCase();
  const bill = getBill(billKey);
  if (Array.isArray(bill.actions)) return bill.actions;
  if (strictReleaseReads) {
    throw releaseReadError(`data/bills/${billKey}.json#actions`, 'release bill detail has no actions array');
  }
  const normalized = identifier.replace(' ', '-');
  return readLegacy(path.join('bills', `${normalized}-actions.json`));
};
