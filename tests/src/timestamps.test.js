import { describe, it, expect } from 'vitest';
import { articleDate, updateTime } from '../../src/lib/timestamps';

describe('Montana editorial timestamps', () => {
  it('keeps late-evening article publication dates in Montana time', () => {
    expect(articleDate('2025-06-21T02:00:00Z')).toBe('Jun 20, 2025');
    expect(articleDate(null)).toBeNull();
  });
  it('applies winter and summer offsets without browser timezone dependence', () => {
    expect(updateTime('2025-01-16T06:30:00Z')).toBe('11:30 PM Jan 15, 2025');
    expect(updateTime('2025-06-21T06:30:00Z')).toBe('12:30 AM Jun 21, 2025');
  });
});
