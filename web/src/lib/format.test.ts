import { formatDate } from './format';
import { describe, it, expect } from 'vitest';

describe('formatDate', () => {
  it('returns valid leap day correctly', () => {
    expect(formatDate('2024-02-29')).toBe('Feb 29, 2024');
  });
  it('returns Invalid Date for impossible dates', () => {
    expect(formatDate('2024-02-30')).toBe('Invalid Date');
  });
  it('returns Invalid Date for bad strings', () => {
    expect(formatDate('bad-date')).toBe('Invalid Date');
  });
});
