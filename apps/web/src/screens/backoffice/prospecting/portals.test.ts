import { describe, expect, it } from 'vitest';

import { PORTALS, latestCounts, parseCount, portalSearchUrl, portalSourceLabel } from './portals';

const zap = PORTALS[0]!;

describe('portalSearchUrl', () => {
  it('searches the name on the portal only', () => {
    const url = new URL(portalSearchUrl(zap, 'Imob "Cedro"', null));
    expect(url.hostname).toBe('www.google.com');
    expect(url.searchParams.get('q')).toBe('site:zapimoveis.com.br "Imob Cedro"');
  });

  it('adds the CRECI digits when known', () => {
    const url = new URL(portalSearchUrl(zap, 'Cedro', '28.115-J'));
    expect(url.searchParams.get('q')).toBe('site:zapimoveis.com.br "Cedro" OR "28115"');
  });
});

describe('parseCount', () => {
  it.each([
    ['75', 75],
    [' 0 ', 0],
    ['1.234', 1234],
    ['', null],
    ['12,5', null],
    ['-3', null],
    ['abc', null],
  ])('%s → %s', (raw, expected) => {
    expect(parseCount(raw)).toBe(expected);
  });
});

describe('latestCounts', () => {
  const rec = (label: string, value: unknown, at: string, status = 'confirmed') => ({
    field: 'active_listings',
    source_label: label,
    value,
    collected_at: at,
    review_status: status,
  });

  it('keeps the newest usable count per portal', () => {
    const label = portalSourceLabel(zap);
    const out = latestCounts([
      rec(label, 10, '2026-11-20T10:00:00Z'),
      rec(label, 42, '2026-11-26T10:00:00Z'),
      rec(label, 99, '2026-11-27T10:00:00Z', 'rejected'),
      rec('Outra fonte', 500, '2026-11-27T10:00:00Z'),
    ]);
    expect(out).toEqual({ zap: { count: 42, collectedAt: '2026-11-26T10:00:00Z' } });
  });
});
