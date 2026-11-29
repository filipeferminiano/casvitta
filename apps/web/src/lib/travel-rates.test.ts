import { describe, expect, it } from 'vitest';

import { nightPrice, type Rate } from './travel-rates';

// The same periods as apps/api/tests/test_travel_pricing.py (CV-U124).
const RATES: Rate[] = [
  { name: 'Baixa', kind: 'base', nightly_cents: 52_000 },
  { name: 'Fim de semana', kind: 'weekdays', nightly_cents: 64_000, weekdays: [5, 6] },
  {
    name: 'Alta',
    kind: 'season',
    nightly_cents: 78_000,
    starts_on: '2026-12-15',
    ends_on: '2027-03-01',
  },
  {
    name: 'Réveillon',
    kind: 'package',
    package_cents: 690_000,
    starts_on: '2026-12-27',
    ends_on: '2027-01-02',
  },
];

describe('host calendar prices (mirror of the API rule)', () => {
  it.each([
    ['2026-11-02', { kind: 'nightly', cents: 52_000 }], // Monday, low season
    ['2026-11-06', { kind: 'nightly', cents: 64_000 }], // Friday
    ['2027-01-15', { kind: 'nightly', cents: 78_000 }], // high season beats the weekend
    ['2026-12-28', { kind: 'package', name: 'Réveillon' }],
    ['2027-01-02', { kind: 'nightly', cents: 78_000 }], // the check-out day is not a package night
  ])('%s', (day, price) => {
    expect(nightPrice(RATES, day)).toEqual(price);
  });

  it('has no price without a base rate', () => {
    expect(nightPrice([], '2026-11-02')).toBeNull();
  });
});
