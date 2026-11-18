import { describe, expect, it, vi } from 'vitest';

const fixtures = vi.hoisted(() => ({ committees: [], bills: [] }));
vi.mock('../../src/lib/server-data', () => ({
  getCommittees: () => fixtures.committees,
  getCommittee: key => fixtures.committees.find(item => item.key === key),
  getBills: () => fixtures.bills,
  compactBillTableRow: bill => [2, bill.key, bill.title, bill.identifier],
}));
vi.mock('../../src/config/session', () => ({ basePath: '/preview' }));
import { getCommitteePageData, getCommitteeTableFiles } from '../../src/lib/committee';

function setup() {
  fixtures.bills = Array.from({ length: 12 }, (_, index) => ({ key: `hb-${index + 1}`, identifier: `HB ${index + 1}`, title: `Title ${index + 1}` }));
  fixtures.committees = [{ key: 'group', bills: fixtures.bills.map(bill => bill.identifier),
    billsUnscheduled: ['HB-1', 'hb2'], billsScheduledByDay: [{ day: '2025-01-20', bills: ['HB 2', 'HB-3'] }],
    billsAwaitingVote: ['HB 4'], billsWithdrawn: ['HB 5'], billsFailed: ['HB 6'],
    billsAdvanced: fixtures.bills.map(bill => bill.identifier), billsBlasted: ['HB 12'] }];
}

describe('committee read models', () => {
  it('preserves category overlap and deduplicates scheduled/unheard counts', () => {
    setup();
    const page = getCommitteePageData('group');
    expect(page.unheardCount).toBe(3);
    expect(page.scheduled[0].bills.map(row => row[3])).toEqual(['HB 2', 'HB 3']);
    expect(page.tables.map(table => [table.id, table.bills.length])).toEqual([
      ['unscheduled', 2], ['awaiting-votes', 1], ['withdrawn', 1], ['failed', 1], ['passed', 12], ['blasted', 1],
    ]);
  });

  it('emits only expandable data files, with stable content-derived names', () => {
    setup();
    const before = getCommitteePageData('group').tables[4].url;
    const files = getCommitteeTableFiles();
    expect(files.size).toBe(1);
    expect(files.get(before.split('/').pop().replace('.json', ''))).toHaveLength(12);
    expect(getCommitteePageData('group').tables[4].url).toBe(before);
    fixtures.bills[0].title = 'Changed title';
    expect(getCommitteePageData('group').tables[4].url).not.toBe(before);
  });
});
