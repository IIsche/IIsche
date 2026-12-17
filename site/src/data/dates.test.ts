import { describe, expect, it } from 'vitest';
import { dateInputInYekaterinburg, formatIsoDate, formatIsoDateTime, toYekaterinburgIsoDate } from './dates';

describe('Yekaterinburg date helpers', () => {
  it('formats ISO timestamps in the Yekaterinburg timezone', () => {
    expect(formatIsoDate('2026-06-01T20:30:00Z')).toBe('02.06.2026');
    expect(formatIsoDateTime('2026-06-01T20:30:00Z')).toContain('02.06.2026');
  });

  it('converts valid date inputs to ISO-8601 with the UTC+5 offset', () => {
    expect(toYekaterinburgIsoDate('2026-06-01')).toBe('2026-06-01T12:00:00+05:00');
    expect(toYekaterinburgIsoDate('2026-02-30')).toBeUndefined();
    expect(toYekaterinburgIsoDate('')).toBeUndefined();
  });

  it('uses the supplied ISO calendar day for a date input', () => {
    expect(dateInputInYekaterinburg('2026-06-01T23:00:00-07:00')).toBe('2026-06-02');
    expect(dateInputInYekaterinburg('not-a-date')).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
