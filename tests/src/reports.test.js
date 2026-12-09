import { describe, expect, it, vi } from 'vitest';
const fixtures = vi.hoisted(() => ({ bills: [] }));
vi.mock('../../src/lib/server-data', () => ({
  getBills: () => fixtures.bills, getArticles: () => [], getLawmakers: () => [],
  progressReportRow: bill => ({ k: bill.key }),
  compactBillTableRow: bill => [2, bill.key, bill.title, bill.identifier],
}));
vi.mock('../../src/config/session', () => ({ basePath: '/preview' }));
import { getBillReport, getProgressRows } from '../../src/lib/reports';

function setup() {
  fixtures.bills = [2, 1, 10].map(n => ({ key: `hb-${n}`, identifier: `HB ${n}`, title: `Bill ${n}`,
    fiscalNoteUrl: n === 1 ? null : '/fiscal.pdf', legalNoteUrl: n === 2 ? '/legal.pdf' : null,
    amendmentsUrl: n === 10 ? '/amendment.pdf' : null, tags: n === 1 ? [] : ['Red Tape Relief bills'],
    progress: [{ step: 'first committee', status: 'passed' }, { step: 'governor', status: n === 2 ? 'passed' : 'blocked' }] }));
}

describe('report read models', () => {
  it('keeps document filters, numeric order and the initial 100 rows', () => {
    setup();
    const fiscal = getBillReport('bills-with-fiscal-notes');
    expect(fiscal.table.bills.map(row => row[3])).toEqual(['HB 2', 'HB 10']);
    expect(fiscal.table.displayLimit).toBe(100);
    expect(getBillReport('bills-with-legal-notes').table.bills).toHaveLength(1);
    expect(getBillReport('bills-with-amendments-proposed').table.bills[0][3]).toBe('HB 10');
    expect(getProgressRows()).toEqual([{ k: 'hb-2' }, { k: 'hb-1' }, { k: 'hb-10' }]);
  });
  it('preserves red-tape summary counts and changes file names when rows change', () => {
    setup();
    const before = getBillReport('red-tape-relief-bills');
    expect(before.counts).toEqual([2, 0, 0, 1]);
    fixtures.bills[0].title = 'New title';
    expect(getBillReport('red-tape-relief-bills').table.url).not.toBe(before.table.url);
    expect(() => getBillReport('../other')).toThrow('Unknown bill report');
  });
});
