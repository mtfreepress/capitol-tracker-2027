import { createHash } from 'node:crypto';
import { compactBillTableRow, getBills, getCalendarIndex, getCalendarDay, getCommittees } from './server-data';
import { basePath } from '../config/session';
import { shortDateWithWeekday } from '../config/utils';

export const hasCalendarActivity = day => Boolean(day && (day.hearings.length || day.floorDebates.length || day.finalVotes.length));
const normalizeName = name => (name || '').toLowerCase().replace(/[,\.]/g, '').replace(/\s+/g, ' ').trim();

export { calendarRedirect } from './calendar-navigation';

export function getCalendarPageData(key) {
  const index = getCalendarIndex();
  const dateData = getCalendarDay(key);
  const committees = getCommittees();
  const bills = getBills().filter(bill => dateData.billsInvolved.includes(bill.identifier));
  const chamberFor = name => committees.find(item => normalizeName(item.name) === normalizeName(name))?.chamber?.toLowerCase() || 'other';
  const tables = [];
  const table = rows => {
    const compact = rows.map(compactBillTableRow).sort((a, b) => +a[3].substring(3) - +b[3].substring(3));
    const hash = createHash('sha256').update(JSON.stringify(compact)).digest('hex');
    const value = { bills: compact, displayLimit: 10, suppressCount: true, url: `${basePath}/calendar-bills/${hash}.json` };
    tables.push(value);
    return value;
  };
  const eventTable = events => {
    const ids = new Set(events.map(event => event.data.bill));
    return table(bills.filter(bill => ids.has(bill.identifier)));
  };
  const hearingNames = [...new Set(dateData.hearings.map(event => event.data.committee).filter(name => typeof name === 'string'))];
  const categories = [
    ['Morning Policy Committees', ['morning-policy']],
    ['Afternoon Policy Committees', ['afternoon-policy']],
    ['Budget Committees', ['morning-fiscal-sub', 'varies-fiscal']],
    ['Other Committees', null],
  ];
  const chambers = ['house', 'senate'].map(chamber => ({
    key: chamber, label: chamber === 'house' ? '🏠 House' : '🏛 Senate',
    hearings: categories.map(([title, matches]) => ({ title,
      committees: hearingNames.filter(name => {
        const committee = committees.find(item => normalizeName(item.name) === normalizeName(name));
        const category = committee?.time && committee?.type ? `${committee.time}-${committee.type}` : 'other';
        return chamberFor(name) === chamber && (matches ? matches.includes(category) : !['morning-policy', 'afternoon-policy', 'morning-fiscal-sub', 'varies-fiscal'].includes(category));
      }).map(name => ({ name, table: eventTable(dateData.hearings.filter(event => event.data.committee === name)) })),
    })).filter(category => category.committees.length),
    debates: dateData.floorDebates.some(event => event.data.billHolder?.toLowerCase() === chamber) ? eventTable(dateData.floorDebates.filter(event => event.data.billHolder?.toLowerCase() === chamber)) : null,
    votes: dateData.finalVotes.some(event => event.data.billHolder?.toLowerCase() === chamber) ? eventTable(dateData.finalVotes.filter(event => event.data.billHolder?.toLowerCase() === chamber)) : null,
  }));
  const otherEvents = events => events.filter(event => !['house', 'senate'].includes(event.data.billHolder?.toLowerCase()));
  const other = {
    hearings: dateData.hearings.some(event => chamberFor(event.data.committee) === 'other'),
    debates: otherEvents(dateData.floorDebates).length ? eventTable(otherEvents(dateData.floorDebates)) : null,
    votes: otherEvents(dateData.finalVotes).length ? eventTable(otherEvents(dateData.finalVotes)) : null,
  };
  const active = hasCalendarActivity(dateData);
  const formattedDate = active ? shortDateWithWeekday(new Date(dateData.date)) : (() => {
    const [month, day, year] = key.split('-').map(Number);
    return new Date(year, month - 1, day).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  })();
  return { dateData, committees, chambers, other, tables, active, formattedDate,
    redirect: active ? null : index.mostRecentActiveDay,
    days: index.dates.map(day => [day.key, hasCalendarActivity(day)]) };
}

export function getCalendarTableFiles() {
  const files = new Map();
  for (const key of getCalendarIndex().dateKeys) {
    for (const table of getCalendarPageData(key).tables) {
      if (table.bills.length > table.displayLimit) files.set(table.url.split('/').pop().replace('.json', ''), table.bills);
    }
  }
  return files;
}
