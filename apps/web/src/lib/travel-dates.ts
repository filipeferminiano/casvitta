/**
 * Trip dates are calendar days (yyyy-mm-dd), never instants: parse them at noon São Paulo time so
 * no time zone moves them to the day before.
 */
import { formatDate } from '@/lib/format';

const TZ = 'America/Sao_Paulo';
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
const DAY_MS = 86_400_000;

export const isIsoDay = (value: string | null | undefined): value is string =>
  typeof value === 'string' && ISO_DAY.test(value) && !Number.isNaN(dayOf(value).getTime());

export function dayOf(iso: string): Date {
  return new Date(`${iso}T12:00:00-03:00`);
}

/** Today in São Paulo as yyyy-mm-dd. */
export function todayIso(now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(now);
}

/** Whole days from `from` to `to` (both yyyy-mm-dd). */
export function daysBetween(from: string, to: string): number {
  return Math.round((dayOf(to).getTime() - dayOf(from).getTime()) / DAY_MS);
}

/** "27/12/2026". */
export const formatIsoDay = (iso: string) => formatDate(dayOf(iso));

/** A window in the board's style: "05–10/02/2027", "26/03–29/03/2027", "27/12/2026–02/01/2027". */
export function formatRange(start: string, end: string): string {
  const [sy, sm, sd] = start.split('-');
  const [ey, em, ed] = end.split('-');
  if (sy !== ey) return `${formatIsoDay(start)}–${formatIsoDay(end)}`;
  if (sm !== em) return `${sd}/${sm}–${ed}/${em}/${ey}`;
  return `${sd}–${ed}/${em}/${ey}`;
}
