import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

const legacyRoot = path.join(process.cwd(), 'src', 'data');
const artifactsRoot = path.join(process.cwd(), '.artifacts');
const strictReleaseReads = process.env.CAPITOL_TRACKER_STRICT_RELEASE === '1';
const basePath = process.env.BASE_PATH ?? '/capitol-tracker-2027';
const cacheServerData = process.env.NODE_ENV === 'production';
const jsonCache = new Map();
let releaseRootCache;

const readJson = filePath => {
  const absolutePath = path.resolve(filePath);
  if (cacheServerData && jsonCache.has(absolutePath)) {
    return jsonCache.get(absolutePath);
  }
  const value = JSON.parse(readFileSync(absolutePath, 'utf8'));
  if (cacheServerData) {
    jsonCache.set(absolutePath, value);
  }
  return value;
};

const releaseReadError = (relativePath, reason) => new Error(
  `Strict release read failed for ${relativePath}: ${reason}. ` +
  'Run npm run pipeline:update:offline or disable CAPITOL_TRACKER_STRICT_RELEASE.'
);

const releaseRoot = () => {
  if (cacheServerData && releaseRootCache !== undefined) return releaseRootCache;
  const pointerPath = path.join(artifactsRoot, 'current.json');
  if (!existsSync(pointerPath)) {
    if (strictReleaseReads) throw releaseReadError('current.json', 'missing .artifacts/current.json');
    if (cacheServerData) releaseRootCache = null;
    return null;
  }
  const pointer = readJson(pointerPath);
  const root = path.join(artifactsRoot, 'releases', pointer.releaseId);
  if (!existsSync(root)) {
    if (strictReleaseReads) throw releaseReadError(pointer.releaseId, 'current release directory is missing');
    if (cacheServerData) releaseRootCache = null;
    return null;
  }
  if (cacheServerData) releaseRootCache = root;
  return root;
};

const readLegacy = relativePath => readJson(path.join(legacyRoot, relativePath));

const publicPath = value => {
  if (!value || typeof value !== 'string') return value ?? null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith('//')) return value;
  if (!value.startsWith('/')) return value;
  if (!basePath || value.startsWith(`${basePath}/`)) return value;
  return `${basePath}${value}`;
};

const billTextAlias = identifier => {
  if (!identifier || typeof identifier !== 'string') return null;
  const billKey = identifier.replace(' ', '-');
  return publicPath(`/bill-texts/${billKey}/${billKey}.pdf`);
};

const billTextRowFields = bill => {
  const textUrl = publicPath(bill.textUrl);
  if (!textUrl) return { hasBillText: false };
  if (textUrl === billTextAlias(bill.identifier)) return { hasBillText: true };
  return { hasBillText: true, textUrl };
};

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
  ...billTextRowFields(bill),
  fiscalNoteUrl: publicPath(bill.fiscalNoteUrl),
  legalNoteUrl: publicPath(bill.legalNoteUrl),
  amendmentsUrl: publicPath(bill.amendmentsUrl),
  vetoMemoUrl: publicPath(bill.vetoMemoUrl),
  vetoPollUrl: publicPath(bill.vetoPollUrl),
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

export const compactBillTableRow = (bill, options = {}) => {
  const row = billTableRow(bill);
  const compactRow = [
    row.key ?? null,
    row.title ?? null,
    row.identifier ?? null,
    row.chamber ?? null,
    row.status ?? null,
    row.explanation ?? null,
    row.hasBillText ? 1 : 0,
    row.textUrl ?? null,
    row.fiscalNoteUrl ?? null,
    row.legalNoteUrl ?? null,
    row.amendmentsUrl ?? null,
    row.vetoMemoUrl ?? null,
    row.vetoPollUrl ?? null,
    row.numArticles ?? null,
    row.sponsor ? [row.sponsor.name ?? null, row.sponsor.party ?? null] : null,
    row.progress,
  ];
  if (options.includeGovernorStatusLabel) {
    compactRow.push(row.governorStatusLabel ?? null);
  }
  return compactRow;
};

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
