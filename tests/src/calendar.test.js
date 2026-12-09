import { describe, expect, it, vi } from 'vitest';
const fixtures = vi.hoisted(() => ({ index: {}, day: {}, committees: [], bills: [] }));
vi.mock('../../src/lib/server-data', () => ({
  getCalendarIndex: () => fixtures.index,
  getCalendarDay: () => fixtures.day,
  getCommittees: () => fixtures.committees,
  getBills: () => fixtures.bills,
  compactBillTableRow: bill => [2, bill.key, bill.title, bill.identifier],
}));
vi.mock('../../src/config/session', () => ({ basePath: '/preview' }));
import { calendarRedirect, getCalendarPageData, getCalendarTableFiles } from '../../src/lib/calendar';

function setup() {
  fixtures.day = { key: '01-07-2025', date: '01/07/2025', billsInvolved: ['HB 1', 'HB 2'],
    hearings: [{ data: { committee: 'HOUSE, JUDICIARY', bill: 'HB 1' } }],
    floorDebates: [{ data: { billHolder: 'senate', bill: 'HB 2' } }], finalVotes: [] };
  fixtures.index = { dateKeys: [fixtures.day.key], dates: [fixtures.day], mostRecentActiveDay: fixtures.day.key };
  fixtures.committees = [{ name: 'House Judiciary', chamber: 'house', time: 'morning', type: 'policy' }];
  fixtures.bills = [1, 2].map(n => ({ key: `hb-${n}`, title: `Title ${n}`, identifier: `HB ${n}` }));
}

describe('calendar read models', () => {
  it('uses the most recent day, then today, then the nearest available day with stable ties', () => {
    const now = new Date(2025, 0, 8);
    expect(calendarRedirect({ mostRecentActiveDay: '01-07-2025' }, now)).toBe('01-07-2025');
    expect(calendarRedirect({ dateKeys: ['01-08-2025'] }, now)).toBe('01-08-2025');
    expect(calendarRedirect({ dateKeys: ['01-07-2025', '01-09-2025'] }, now)).toBe('01-07-2025');
    expect(calendarRedirect({ dateKeys: [] }, now)).toBeNull();
  });
  it('preserves chamber/category matching and keeps event detail out of navigation props', () => {
    setup();
    const page = getCalendarPageData(fixtures.day.key);
    expect(page.active).toBe(true);
    expect(page.days).toEqual([['01-07-2025', true]]);
    expect(page.chambers[0].hearings[0].title).toBe('Morning Policy Committees');
    expect(page.chambers[0].hearings[0].committees[0].table.bills[0][3]).toBe('HB 1');
    expect(page.chambers[1].debates.bills[0][3]).toBe('HB 2');
    expect(page.redirect).toBeNull();
  });
  it('retains the no-activity redirect and emits full-list files only for expandable tables', () => {
    setup();
    fixtures.day.hearings = []; fixtures.day.floorDebates = [];
    expect(getCalendarPageData(fixtures.day.key).redirect).toBe('01-07-2025');
    expect(getCalendarTableFiles().size).toBe(0);
    fixtures.bills = Array.from({ length: 11 }, (_, n) => ({ key: `hb-${n+1}`, title: `Title ${n}`, identifier: `HB ${n+1}` }));
    fixtures.day.billsInvolved = fixtures.bills.map(bill => bill.identifier);
    fixtures.day.finalVotes = fixtures.bills.map(bill => ({ data: { bill: bill.identifier, billHolder: 'house' } }));
    const files = getCalendarTableFiles();
    expect(files.size).toBe(1);
    expect([...files.values()][0]).toHaveLength(11);
    fixtures.bills[0].title = 'Changed';
    expect([...getCalendarTableFiles().keys()][0]).not.toBe([...files.keys()][0]);
  });
});
