import { describe, expect, it } from 'vitest';
import { formatPercent } from './index';

describe('formatPercent', () => {
  it('adds a percent sign and formats decimal values for Russian UI', () => {
    expect(formatPercent(80)).toBe('80%');
    expect(formatPercent(3.5)).toBe('3,5%');
  });
});
