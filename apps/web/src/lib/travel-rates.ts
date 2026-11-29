/**
 * The price shown on each night of the host calendar (TB1). Mirrors
 * apps/api/app/domains/travel/pricing.py `nightly_rate`: a package night shows "pacote"; else the
 * season covering it (the one starting latest), else a weekday period, else the base rate.
 * Quotes always come from the API; this is display only.
 */
export type Rate = {
  name: string;
  kind: 'base' | 'weekdays' | 'season' | 'package';
  nightly_cents?: number | null;
  package_cents?: number | null;
  starts_on?: string | null;
  ends_on?: string | null; // check-out day (exclusive)
  weekdays?: number[] | null; // ISO: 1 = Monday … 7 = Sunday
};

const isoWeekday = (day: string) => {
  const d = new Date(`${day}T12:00:00Z`).getUTCDay();
  return d === 0 ? 7 : d;
};

const covers = (rate: Rate, day: string) =>
  Boolean(rate.starts_on && rate.ends_on && rate.starts_on <= day && day < rate.ends_on);

export type NightPrice =
  { kind: 'package'; name: string } | { kind: 'nightly'; cents: number } | null;

export function nightPrice(rates: Rate[], day: string): NightPrice {
  const pkg = rates.find((r) => r.kind === 'package' && covers(r, day));
  if (pkg) return { kind: 'package', name: pkg.name };
  const seasons = rates
    .filter((r) => r.kind === 'season' && covers(r, day))
    .sort((a, b) => (b.starts_on ?? '').localeCompare(a.starts_on ?? ''));
  const rate =
    seasons[0] ??
    rates.find((r) => r.kind === 'weekdays' && r.weekdays?.includes(isoWeekday(day))) ??
    rates.find((r) => r.kind === 'base');
  return rate?.nightly_cents ? { kind: 'nightly', cents: rate.nightly_cents } : null;
}
