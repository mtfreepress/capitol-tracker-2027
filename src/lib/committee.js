// Server-only read model assembly. Source acquisition stays in packages/interface.
import { createHash } from 'node:crypto';
import { compactBillTableRow, getBills, getCommittee, getCommittees } from './server-data';
import { basePath } from '../config/session';

const normalize = value => (value || '').replace(/\s+|-/g, '').toUpperCase();
const matching = (bills, identifiers) => {
  const keys = new Set((identifiers || []).map(normalize));
  return bills.filter(bill => keys.has(normalize(bill.identifier)));
};

export function getCommitteePageData(key) {
  const committee = getCommittee(key);
  const bills = matching(getBills(), committee.bills);
  const scheduled = (committee.billsScheduledByDay || []).map(day => ({
    date: day.day,
    bills: (day.bills || []).map(id => bills.find(bill => normalize(bill.identifier) === normalize(id))).filter(Boolean),
  }));
  const unscheduled = matching(bills, committee.billsUnscheduled);
  const table = (id, rows, displayLimit = 5, suppressCount = false) => {
    const compact = rows.map(compactBillTableRow);
    // Match BillTable's stable numeric sort, retaining the source order on ties.
    compact.sort((a, b) => +a[3].substring(3) - +b[3].substring(3));
    const hash = createHash('sha256').update(JSON.stringify(compact)).digest('hex');
    return { id, bills: compact, displayLimit, suppressCount,
      url: `${basePath}/committee-bills/${hash}.json` };
  };
  return {
    committee,
    unheardCount: new Set([...unscheduled, ...scheduled.flatMap(day => day.bills)]).size,
    scheduled: scheduled.map((day, index) => ({ date: day.date, ...table(`scheduled-${index}`, day.bills, 10, true) })),
    tables: [
      table('unscheduled', unscheduled),
      table('awaiting-votes', matching(bills, committee.billsAwaitingVote)),
      table('withdrawn', matching(bills, committee.billsWithdrawn)),
      table('failed', matching(bills, committee.billsFailed)),
      table('passed', matching(bills, committee.billsAdvanced)),
      table('blasted', matching(bills, committee.billsBlasted), 10),
    ],
  };
}

export function getCommitteeTableFiles() {
  const files = new Map();
  for (const { key } of getCommittees()) {
    const { scheduled, tables } = getCommitteePageData(key);
    for (const table of [...scheduled, ...tables]) {
      if (table.bills.length > table.displayLimit) files.set(table.url.split('/').pop().replace('.json', ''), table.bills);
    }
  }
  return files;
}
