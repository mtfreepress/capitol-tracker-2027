import { afterEach, expect, it, vi } from 'vitest';
import DistrictMatcher from '../../src/js/DistrictMatcher';

afterEach(() => vi.unstubAllGlobals());

it('uses current official services to join a geocoded address to its House/Senate districts', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => ({ candidates: [{ address: 'Public test address', location: { x: 1, y: 2 } }] }) })
    .mockResolvedValueOnce({ ok: true, json: async () => ({ features: [{ attributes: { District: '82' } }] }) });
  vi.stubGlobal('fetch', fetch);
  const callback = vi.fn(), fallback = vi.fn();
  await new DistrictMatcher().matchAddressToLawmakers('Public test address', callback, fallback);
  expect(callback).toHaveBeenCalledWith({ hd: 'HD 82', sd: 'SD 41', location: 'Public test address' });
  expect(fallback).not.toHaveBeenCalled();
  expect(fetch.mock.calls[0][0]).toContain('msdi_address_locator_geocode_v1/GeocodeServer/findAddressCandidates');
  expect(fetch.mock.calls[1][0]).toContain('msdi_administrative_boundaries_map_v1/MapServer/63/query');
});

it('rejects retired-service HTML strings instead of reporting an address match', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => '<html>Retired service</html>' })));
  await expect(new DistrictMatcher().geocode('address')).rejects.toThrow('Invalid district service response');
});

it('handles valid empty geocoder results without inventing a district', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ candidates: [] }) })));
  const fallback = vi.fn(), callback = vi.fn();
  await new DistrictMatcher().matchAddressToLawmakers('No match', callback, fallback);
  expect(fallback).toHaveBeenCalledOnce();
  expect(callback).not.toHaveBeenCalled();
});
