import { describe, expect, it, vi } from 'vitest';
const fixtures = vi.hoisted(() => ({ bills: [], lawmakers: [] }));
vi.mock('../../src/lib/server-data', () => ({
  getBills: () => fixtures.bills, getLawmakers: () => fixtures.lawmakers,
  getBillCategories: () => [{ category: 'Visible', show: true, order: 2 }, { category: 'Hidden', show: false }],
  getProcessAnnotations: () => [{ key: 'howBillsMove', content: 'Process' }],
  getGovernor: () => ({ text: '', articles: [] }), getHouse: () => ({}), getSenate: () => ({}), getCommittees: () => [],
  lawmakerRosterRow: member => [member.key],
  compactBillTableRow: bill => [2, bill.key, bill.title, bill.identifier, null, null, null, null, null, null, { g: bill.governorStatusLabel }],
}));
// The assembly uses only this field from the shared row decoder.
vi.mock('../../src/components/BillTable', () => ({ expandBillRow: row => ({ governorStatusLabel: row[10]?.g }) }));
vi.mock('../../src/config/session', () => ({ basePath: '/preview' }));
import { getHomeData, getAllBillsData, getGovernorData, getChamberData, getLandingFiles } from '../../src/lib/landing';
import { loadGeneratedRows } from '../../src/lib/generated-rows';

const progress = ['first chamber', 'second chamber', 'reconciliation'].map(step => ({ step, status: 'passed' }));
function setup() {
  fixtures.bills = [
    { key: 'hb-2', identifier: 'HB 2', title: 'Budget', type: 'budget bill', isMajorBill: true, majorBillCategory: 'Visible', hasBeenSentToGovernor: true, governorStatusLabel: 'Signed', progress },
    { key: 'hb-3', identifier: 'HB 3', title: 'Pending', type: 'house bill', hasBeenSentToGovernor: false, governorStatusLabel: 'Vetoed', progress },
    { key: 'hj-1', identifier: 'HJ 1', title: 'Resolution', type: 'joint resolution', hasBeenSentToGovernor: true, governorStatusLabel: 'Signed', progress },
  ];
  fixtures.lawmakers = [{ key: 'member', title: 'Rep.', name: 'Member', party: 'R', district: 'HD 1', locale: 'Town', isActive: true, chamber: 'house' }];
}

describe('landing read models', () => {
  it('keeps preseason lawmakers with absent city/phone data usable by the search loader', async () => {
    setup();
    fixtures.lawmakers[0].locale = null;
    fixtures.lawmakers[0].phone = null;
    const data = getHomeData();
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => JSON.parse(JSON.stringify(data.lawmakerIndex)) })));
    try {
      const rows = await loadGeneratedRows(data.lawmakerIndexUrl, 'lookup-lawmakers');
      expect(rows[0][2]).toBe('Member');
    } finally { vi.unstubAllGlobals(); }
  });
  it('preserves visible categories and complete scoped indexes, with content-derived URLs', () => {
    setup();
    const before = getHomeData();
    expect(before.categories.map(category => category.category)).toEqual(['Visible']);
    expect(before.billIndex).toHaveLength(3);
    expect(before.lawmakerIndex[0][8]).toBe(1);
    expect(getLandingFiles().lookups.size).toBe(2);
    fixtures.bills[0].title = 'Updated title';
    expect(getHomeData().billIndexUrl).not.toBe(before.billIndexUrl);
  });
  it('retains all-bills groups including empty types and the 100-row initial limit', () => {
    setup();
    const data = getAllBillsData();
    expect(data.totalCount).toBe(3);
    expect(data.groups).toHaveLength(9);
    expect(data.groups[0].table.displayLimit).toBe(100);
    expect(data.groups.reduce((count, group) => count + group.table.bills.length, 0)).toBe(3);
  });
  it('excludes resolutions from governor counts and signed/vetoed bills from the not-sent list', () => {
    setup();
    const data = getGovernorData();
    expect(data.transmittedCount).toBe(1);
    expect(data.pendingCount).toBe(0);
    expect(data.groups.signed.bills).toHaveLength(1);
    expect(data.groups.vetoed.bills).toHaveLength(1);
    expect(getChamberData('house').lawmakers).toHaveLength(1);
    fixtures.lawmakers[0].isActive = false;
    expect(getChamberData('house').lawmakers).toHaveLength(0);
  });
});
