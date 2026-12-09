import { describe, expect, it } from 'vitest';

import {
  billIdentifier,
  parseConcurrency,
} from '../../scripts/pipeline/fetch-bill-actions.mjs';

describe('bill action downloader', () => {
  it('formats bill identifiers used by action filenames', () => {
    expect(billIdentifier({ billType: 'HB', billNumber: 2 })).toBe('HB-2');
  });

  it('accepts bounded concurrency values', () => {
    expect(parseConcurrency('1')).toBe(1);
    expect(parseConcurrency('16')).toBe(16);
    expect(parseConcurrency('64')).toBe(64);
  });

  it('rejects invalid concurrency values', () => {
    for (const value of ['0', '65', 'nope']) {
      expect(() => parseConcurrency(value)).toThrow();
    }
  });
});
