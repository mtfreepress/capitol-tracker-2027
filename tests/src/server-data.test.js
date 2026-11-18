import { afterEach, describe, expect, it } from 'vitest';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const originalCwd = process.cwd();
const originalStrict = process.env.CAPITOL_TRACKER_STRICT_RELEASE;
const moduleUrl = pathToFileURL(path.join(originalCwd, 'src/lib/server-data.js')).href;

const writeJson = (root, relativePath, value) => {
  const filePath = path.join(root, relativePath);
  mkdirSync(path.dirname(filePath), { recursive: true });
  writeFileSync(filePath, `${JSON.stringify(value)}\n`, 'utf8');
};

const importServerData = async () =>
  import(`${moduleUrl}?cacheBust=${Date.now()}-${Math.random()}`);

const makeWorkspace = () => mkdtempSync(path.join(tmpdir(), 'capitol-server-data-'));

const seedRelease = (root) => {
  writeJson(root, '.artifacts/current.json', { releaseId: 'release-1' });
  const release = '.artifacts/releases/release-1';
  writeJson(root, `${release}/data/pages/contact.json`, { text: 'Contact from release' });
  writeJson(root, `${release}/data/pages/header.json`, { updateTime: '2026-01-01T00:00:00Z' });
  writeJson(root, `${release}/data/pages/navigation.json`, {
    house: { republicans: 58, democrats: 42 },
    senate: { republicans: 32, democrats: 18 },
  });
  writeJson(root, `${release}/data/collections/bills.json`, [
    {
      key: 'hb-1',
      identifier: 'HB 1',
      title: 'Release bill',
      textUrl: '/bill-texts/HB-1/HB-1.pdf',
      fiscalNoteUrl: '/fiscal-notes/HB-1/HB0001_1.pdf',
      vetoMemoUrl: 'https://example.com/veto.pdf',
    },
  ]);
  writeJson(root, `${release}/data/bills/hb-1.json`, {
    key: 'hb-1',
    identifier: 'HB 1',
    title: 'Release bill detail',
    actions: [{ date: '2025-01-01', description: 'Introduced' }],
  });
  writeJson(root, `${release}/data/calendar/index.json`, {
    dateKeys: ['01-01-2025'],
    dates: [{ key: '01-01-2025', date: '2025-01-01' }],
  });
  writeJson(root, `${release}/data/calendar/days/01-01-2025.json`, {
    key: '01-01-2025',
    hearings: [],
    floorDebates: [],
    finalVotes: [],
  });
};

const seedLegacy = (root) => {
  writeJson(root, 'src/data/contact.json', { text: 'Contact from legacy' });
  writeJson(root, 'src/data/bills.json', [
    { key: 'hb-1', identifier: 'HB 1', title: 'Legacy bill' },
  ]);
  writeJson(root, 'src/data/calendar.json', {
    dateMap: {
      '01-01-2025': { key: '01-01-2025', hearings: ['legacy'] },
    },
  });
};

afterEach(() => {
  process.chdir(originalCwd);
  if (originalStrict === undefined) {
    delete process.env.CAPITOL_TRACKER_STRICT_RELEASE;
  } else {
    process.env.CAPITOL_TRACKER_STRICT_RELEASE = originalStrict;
  }
});

describe('server-data release reads', () => {
  it('reads release data when strict release mode is enabled', async () => {
    const workspace = makeWorkspace();
    try {
      seedRelease(workspace);
      seedLegacy(workspace);
      process.chdir(workspace);
      process.env.CAPITOL_TRACKER_STRICT_RELEASE = '1';

      const serverData = await importServerData();

      expect(serverData.getContact().text).toBe('Contact from release');
      expect(serverData.getBills()[0].title).toBe('Release bill');
      expect(serverData.billTableRow(serverData.getBills()[0])).toMatchObject({
        hasBillText: true,
        fiscalNoteUrl: '/capitol-tracker-2027/fiscal-notes/HB-1/HB0001_1.pdf',
        vetoMemoUrl: 'https://example.com/veto.pdf',
      });
      expect(serverData.billTableRow(serverData.getBills()[0])).not.toHaveProperty('textUrl');
      expect(serverData.compactBillTableRow(serverData.getBills()[0])).toEqual([
        2,
        'hb-1',
        'Release bill',
        'HB 1',
        null,
        null,
        37,
        '.....',
        null,
        [
          '/capitol-tracker-2027/fiscal-notes/HB-1/HB0001_1.pdf',
          'https://example.com/veto.pdf',
        ],
      ]);
      expect(serverData.getBill('hb-1').title).toBe('Release bill detail');
      expect(serverData.getBillActions('HB 1')).toEqual([
        { date: '2025-01-01', description: 'Introduced' },
      ]);
      expect(serverData.getCalendarDay('01-01-2025').key).toBe('01-01-2025');
      expect(serverData.getShellData().navigation.house.republicans).toBe(58);
    } finally {
      rmSync(workspace, { recursive: true, force: true });
    }
  });

  it('throws instead of falling back to src/data in strict release mode', async () => {
    const workspace = makeWorkspace();
    try {
      seedLegacy(workspace);
      process.chdir(workspace);
      process.env.CAPITOL_TRACKER_STRICT_RELEASE = '1';

      const serverData = await importServerData();

      expect(() => serverData.getContact()).toThrow(/Strict release read failed/);
      expect(() => serverData.getBills()).toThrow(/Strict release read failed/);
    } finally {
      rmSync(workspace, { recursive: true, force: true });
    }
  });

  it('requires release data even when the old strict flag is absent', async () => {
    const workspace = makeWorkspace();
    try {
      seedLegacy(workspace);
      process.chdir(workspace);
      delete process.env.CAPITOL_TRACKER_STRICT_RELEASE;

      const serverData = await importServerData();

      expect(() => serverData.getContact()).toThrow(/Strict release read failed/);
      expect(() => serverData.getBills()).toThrow(/Strict release read failed/);
      expect(() => serverData.getCalendarDay('01-01-2025')).toThrow(/Strict release read failed/);
    } finally {
      rmSync(workspace, { recursive: true, force: true });
    }
  });
});
