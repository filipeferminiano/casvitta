/** Formatting shared by the travel screens. Money in integer cents, dates as calendar days. */
import { formatBRL } from '@/lib/format';
import type { StayCardData } from '@/lib/data/travel';

/** "R$ 6.900", whole reais when the cents are zero (prices are set in reais). */
export const money = (cents: number) => formatBRL(cents).replace(/,00$/, '');

/** "16/07" from yyyy-mm-dd. */
export const dayMonth = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

/** "16/07/2027" from yyyy-mm-dd. */
export const fullDate = (iso: string) =>
  `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

export type CardPrice =
  | { kind: 'total'; cents: number; nights: number }
  | { kind: 'package'; cents: number; nights: number }
  | { kind: 'nightly'; cents: number }
  | { kind: 'none' };

/** What a card shows: the total for the dates, else the package, else "a partir de" per night. */
export function cardPrice(
  card: StayCardData,
  pkg?: { cents: number | null | undefined; nights: number | null | undefined },
): CardPrice {
  if (card.quote)
    return { kind: 'total', cents: card.quote.total_cents, nights: card.quote.nights };
  if (pkg?.cents && pkg.nights) return { kind: 'package', cents: pkg.cents, nights: pkg.nights };
  if (card.from_nightly_cents) return { kind: 'nightly', cents: card.from_nightly_cents };
  return { kind: 'none' };
}

/** GA4 price bucket for partner offers and stays: never the exact price. */
export function priceBucket(cents: number): string {
  const reais = cents / 100;
  if (reais < 300) return '0-300';
  if (reais < 600) return '300-600';
  if (reais < 1000) return '600-1000';
  if (reais < 3000) return '1000-3000';
  return '3000+';
}

/** The day before a yyyy-mm-dd (calendar arithmetic in UTC, no time zone involved). */
export function previousDay(iso: string): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 1);
  return day.toISOString().slice(0, 10);
}
