import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { basePath } from '../config/session';

const artifactsRoot = path.join(process.cwd(), '.artifacts');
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
  'Run npm run pipeline:update:offline to prepare a validated release.'
);

const releaseRoot = () => {
  if (cacheServerData && releaseRootCache !== undefined) return releaseRootCache;
  const pointerPath = path.join(artifactsRoot, 'current.json');
  if (!existsSync(pointerPath)) {
    throw releaseReadError('current.json', 'missing .artifacts/current.json');
  }
  const pointer = readJson(pointerPath);
  requireKey(pointer.releaseId);
  const root = path.join(artifactsRoot, 'releases', pointer.releaseId);
  if (!existsSync(root)) {
    throw releaseReadError(pointer.releaseId, 'current release directory is missing');
  }
  if (cacheServerData) releaseRootCache = root;
  return root;
};

const requireKey = key => {
  if (typeof key !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_'-]*$/.test(key)) {
    throw new Error(`Invalid release entity key: ${key}`);
  }
  return key;
};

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

const readRelease = relativePath => {
  const releasePath = path.join(releaseRoot(), relativePath);
  if (!existsSync(releasePath)) throw releaseReadError(relativePath, 'release file is missing');
  return readJson(releasePath);
};

export const getReleaseRoot = releaseRoot;

export const getPageData = name =>
  readRelease(`data/pages/${requireKey(name)}.json`);

export const getBills = () =>
  readRelease('data/collections/bills.json');

const BILL_TABLE_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];
const COMPACT_BILL_ROW_VERSION = 2;
const CHAMBER_CODES = { house: 'h', senate: 's' };
const STATUS_CODES = { live: 'l', stalled: 's', 'became-law': 'b' };
const PROGRESS_CODES = { future: 'f', current: 'c', passed: 'p', blocked: 'b', skipped: 's' };
const PROGRESS_LABEL_CODES = {
  Advanced: 'A',
  'Amendment suggested': 'AS',
  'Became law unsigned': 'BU',
  'Became law with line-item vetoes': 'BL',
  'Blast motion not taken up': 'BM',
  'Failed in House': 'FH',
  'Failed in Senate': 'FS',
  Introduced: 'I',
  'Missed deadline': 'MD',
  'No agreement between chambers': 'NA',
  'No committee action before deadline': 'NC',
  'Not required': 'NR',
  Passed: 'P',
  'Passed House': 'PH',
  'Passed Senate': 'PS',
  Pending: 'PE',
  Signed: 'S',
  Tabled: 'T',
  Vetoed: 'V',
  'Veto Override Pending': 'VP',
  'Veto Overridden': 'VO',
  Withdrawn: 'W',
};
const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DOC_FLAGS = [
  ['textUrl', 2],
  ['fiscalNoteUrl', 4],
  ['legalNoteUrl', 8],
  ['amendmentsUrl', 16],
  ['vetoMemoUrl', 32],
  ['vetoPollUrl', 64],
];

const progressStep = (bill, stepName) => (
  Array.isArray(bill.progress)
    ? bill.progress.find(step => step.step === stepName)
    : null
);

const shortDateLabel = value => {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.valueOf())) return null;
  return `${MONTH_LABELS[parsed.getMonth()]} ${parsed.getDate()}`;
};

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
  let flags = row.hasBillText ? 1 : 0;
  const docs = [];
  for (const [field, flag] of DOC_FLAGS) {
    if (row[field]) {
      flags |= flag;
      docs.push(row[field]);
    }
  }
  const extra = {};
  if (row.explanation) extra.e = row.explanation;
  if (row.numArticles) extra.n = row.numArticles;
  if (options.includeGovernorStatusLabel && row.governorStatusLabel) {
    extra.g = row.governorStatusLabel;
  }

  const compactRow = [
    COMPACT_BILL_ROW_VERSION,
    row.key ?? null,
    row.title ?? null,
    row.identifier ?? null,
    CHAMBER_CODES[row.chamber] ?? row.chamber ?? null,
    STATUS_CODES[row.status] ?? row.status ?? null,
    flags,
    (row.progress || []).map(status => PROGRESS_CODES[status] ?? '.').join(''),
    row.sponsor ? [row.sponsor.name ?? null, row.sponsor.party ?? null] : null,
    docs.length > 0 ? docs : null,
    Object.keys(extra).length > 0 ? extra : null,
  ];
  while (compactRow.length > 0 && compactRow[compactRow.length - 1] === null) {
    compactRow.pop();
  }
  return compactRow;
};

export const progressReportRow = bill => ({
  k: bill.key,
  i: bill.identifier,
  p: Array.isArray(bill.progress)
    ? bill.progress.map(({ status, statusLabel, statusDate }) => [
        PROGRESS_CODES[status] ?? status ?? '.',
        PROGRESS_LABEL_CODES[statusLabel] ?? statusLabel ?? null,
        shortDateLabel(statusDate),
      ])
    : [],
});

export const lawmakerRosterRow = lawmaker => [
  lawmaker.key,
  lawmaker.name,
  lawmaker.party,
  lawmaker.district,
  lawmaker.locale,
  lawmaker.imageSlug,
];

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
  readRelease('data/collections/lawmakers.json');

export const getCommittees = () =>
  readRelease('data/collections/committees.json');

export const getNavigation = () =>
  readRelease('data/pages/navigation.json');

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
  readRelease('data/calendar/index.json');

export const getCalendarIndex = getCalendar;

export const getBill = key => readRelease(`data/bills/${requireKey(key)}.json`);

export const getLawmaker = key => readRelease(`data/lawmakers/${requireKey(key)}.json`);

export const getCommittee = key => readRelease(`data/committees/${requireKey(key)}.json`);

export const getCalendarDay = key => readRelease(`data/calendar/days/${requireKey(key)}.json`);

export const getBillActions = identifier => {
  const billKey = identifier.replace(' ', '-').toLowerCase();
  const bill = getBill(billKey);
  if (!Array.isArray(bill.actions)) {
    throw releaseReadError(`data/bills/${billKey}.json#actions`, 'release bill detail has no actions array');
  }
  return bill.actions;
};
