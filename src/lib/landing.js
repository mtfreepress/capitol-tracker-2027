// Server-only landing/read-model assembly from the immutable canonical release.
import { createHash } from 'node:crypto';
import { expandBillRow } from '../components/BillTable';
import { compactBillTableRow, getBills, getLawmakers, getBillCategories, getProcessAnnotations, getGovernor, getHouse, getSenate, getCommittees, lawmakerRosterRow } from './server-data';
import { basePath } from '../config/session';

export const BILL_TYPES = ['budget bill', 'house bill', 'senate bill', 'constitutional amendment', 'revenue resolution', 'study resolution', 'house resolution', 'senate resolution', 'joint resolution'];
const dataUrl = (directory, rows) => `${basePath}/${directory}/${createHash('sha256').update(JSON.stringify(rows)).digest('hex')}.json`;
const table = (id, rows, displayLimit = 5, suppressCount = false) => {
  const bills = [...rows].sort((a, b) => +a[3].substring(3) - +b[3].substring(3));
  return { id, bills, displayLimit, suppressCount, url: dataUrl('page-bills', bills) };
};

export function getHomeData() {
  const bills = getBills(), lawmakers = getLawmakers();
  const billIndex = bills.map(({ key, identifier, title }) => [key, identifier, title]);
  const lawmakerIndex = lawmakers.map(({ key, title, name, party, district, locale, phone, email, isActive }) => [key, title, name, party, district, locale || '', phone, email, isActive ? 1 : 0]);
  return { billIndex, lawmakerIndex, billIndexUrl: dataUrl('lookup-data', billIndex), lawmakerIndexUrl: dataUrl('lookup-data', lawmakerIndex),
    howBillsMove: getProcessAnnotations().find(item => item.key === 'howBillsMove')?.content || null,
    categories: getBillCategories().filter(item => item.show).sort((a, b) => a.order - b.order).map(category => ({ ...category,
      table: table(category.category, bills.filter(bill => bill.isMajorBill && bill.majorBillCategory === category.category).map(compactBillTableRow), 15, true) })),
  };
}

export function getAllBillsData() {
  const bills = getBills();
  return { totalCount: bills.length, groups: BILL_TYPES.map(type => ({ type,
    table: table(type, bills.filter(bill => bill.type === type).map(compactBillTableRow), 100) })) };
}

export function getChamberData(chamber) {
  return { data: chamber === 'house' ? getHouse() : getSenate(),
    lawmakers: getLawmakers().filter(member => member.chamber === chamber && member.isActive).map(lawmakerRosterRow),
    committees: getCommittees().filter(committee => committee.chamber === chamber),
  };
}

export function getGovernorData() {
  const regular = getBills().filter(bill => ['house bill', 'senate bill', 'budget bill'].includes(bill.type));
  const sent = regular.filter(bill => bill.hasBeenSentToGovernor);
  const notSent = regular.filter(bill => !bill.hasBeenSentToGovernor && ['first chamber', 'second chamber'].every(step => bill.progress.find(item => item.step === step)?.status === 'passed') && (!bill.progress.find(item => item.step === 'reconciliation') || ['passed', 'skipped'].includes(bill.progress.find(item => item.step === 'reconciliation').status)));
  const compact = bills => bills.map(bill => compactBillTableRow(bill, { includeGovernorStatusLabel: true }));
  const transmitted = compact(sent), pending = compact(notSent), all = [...transmitted, ...pending];
  const status = row => expandBillRow(row).governorStatusLabel;
  const selected = label => all.filter(row => status(row) === label);
  const cleanPending = pending.filter(row => !['Signed', 'Vetoed'].includes(status(row)));
  const groups = {
    awaiting: table('awaiting', transmitted.filter(row => status(row) === 'Pending')),
    vetoed: table('vetoed', selected('Vetoed')),
    overridesPending: table('overrides-pending', selected('Veto Override Pending')),
    amendments: table('amendments', selected('Amendment suggested')),
    overridden: table('overridden', selected('Veto Overridden')),
    lineItems: table('line-items', selected('Became law with line-item vetoes')),
    signed: table('signed', selected('Signed')),
    pending: table('pending', cleanPending), unsigned: table('unsigned', selected('Became law unsigned')),
  };
  return { ...getGovernor(), transmittedCount: transmitted.length, pendingCount: cleanPending.length, groups };
}

export function getLandingFiles() {
  const home = getHomeData();
  const lookups = new Map([[home.billIndexUrl, home.billIndex], [home.lawmakerIndexUrl, home.lawmakerIndex]]);
  const tables = [...home.categories.map(category => category.table), ...getAllBillsData().groups.map(group => group.table), ...Object.values(getGovernorData().groups)];
  const lists = new Map();
  for (const item of tables) {
    // Large initial views hydrate from a generated file; small tables need the
    // full list only when expanding beyond their initial visible rows.
    if (item.bills.length && (item.displayLimit > 10 || item.bills.length > item.displayLimit)) lists.set(item.url, item.bills);
  }
  return { lookups, lists };
}
