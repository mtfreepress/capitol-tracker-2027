import { afterEach, describe, expect, it, vi } from 'vitest';
import { loadGeneratedRows } from '../../src/lib/generated-rows';
afterEach(() => vi.unstubAllGlobals());

describe('generated read-model loading', () => {
  it('shares in-flight lookup requests and validates the index kind', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => [['hb-2', 'HB 2', 'Budget']] });
    vi.stubGlobal('fetch', fetch);
    const first = loadGeneratedRows('/lookup/shared.json', 'lookup-bills');
    expect(loadGeneratedRows('/lookup/shared.json', 'lookup-bills')).toBe(first);
    expect(await first).toEqual([['hb-2', 'HB 2', 'Budget']]);
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it('retries failed/invalid responses instead of caching them', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ invalid: true }) })
      .mockResolvedValueOnce({ ok: true, json: async () => [[2, 'hb-2', 'Budget', 'HB 2']] });
    vi.stubGlobal('fetch', fetch);
    await expect(loadGeneratedRows('/lists/retry.json')).rejects.toThrow();
    await expect(loadGeneratedRows('/lists/retry.json')).rejects.toThrow();
    await expect(loadGeneratedRows('/lists/retry.json')).resolves.toHaveLength(1);
    expect(fetch).toHaveBeenCalledTimes(3);
  });
});


it('does not retain a successful response whose bill count is incorrect', async () => {
  const fetch = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => [] })
    .mockResolvedValueOnce({ ok: true, json: async () => [[2, 'hb-2', 'Budget', 'HB 2']] });
  vi.stubGlobal('fetch', fetch);
  await expect(loadGeneratedRows('/lists/count-retry.json', 'bills', 1)).rejects.toThrow();
  await expect(loadGeneratedRows('/lists/count-retry.json', 'bills', 1)).resolves.toHaveLength(1);
  expect(fetch).toHaveBeenCalledTimes(2);
});
