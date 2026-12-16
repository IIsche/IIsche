const EKATERINBURG_OFFSET_MS = 5 * 60 * 60 * 1_000;
const EKATERINBURG_TIME_ZONE = 'Asia/Yekaterinburg';

function parseDate(value: string | Date): Date | null {
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatIsoDate(value: string | Date): string {
  const date = parseDate(value);
  if (!date) return '—';
  return new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: EKATERINBURG_TIME_ZONE,
  }).format(date);
}

export function formatIsoDateTime(value: string | Date): string {
  const date = parseDate(value);
  if (!date) return '—';
  return new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: EKATERINBURG_TIME_ZONE,
  }).format(date);
}

export function todayInYekaterinburg(): string {
  return new Date(Date.now() + EKATERINBURG_OFFSET_MS).toISOString().slice(0, 10);
}

/** Convert a date-input value into an ISO-8601 timestamp with Yekaterinburg's UTC+5 offset. */
export function toYekaterinburgIsoDate(value: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined;
  const [year, month, day] = value.split('-').map(Number);
  const parsed = new Date(Date.UTC(year, month - 1, day));
  if (parsed.getUTCFullYear() !== year || parsed.getUTCMonth() !== month - 1 || parsed.getUTCDate() !== day) {
    return undefined;
  }
  return `${value}T12:00:00+05:00`;
}

export function dateInputInYekaterinburg(value?: string | null): string {
  if (!value) return todayInYekaterinburg();
  const parsed = parseDate(value);
  if (!parsed) return todayInYekaterinburg();
  const parts = new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone: EKATERINBURG_TIME_ZONE,
  }).formatToParts(parsed);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  const year = part('year');
  const month = part('month');
  const day = part('day');
  return year && month && day ? `${year}-${month}-${day}` : todayInYekaterinburg();
}
