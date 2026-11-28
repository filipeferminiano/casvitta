import { describe, expect, it } from 'vitest';

import { daysBetween, formatRange, isIsoDay, todayIso } from './travel-dates';
import {
  filterKeys,
  isPlainQuery,
  parseTravelQuery,
  toStaySearch,
  travelQueryString,
  travelResultsHref,
} from './travel-search-params';

describe('travel search URLs', () => {
  it('builds the results URL; default guests and missing dates stay out', () => {
    expect(
      travelResultsHref(
        { state: 'RS', slug: 'gramado' },
        { checkin: '2027-07-16', checkout: '2027-07-20', guests: 3, filters: ['pet'] },
      ),
    ).toBe('/viajar/rs/gramado/hospedagens?entrada=2027-07-16&saida=2027-07-20&hospedes=3&pet=1');
    expect(travelQueryString({ checkin: '', checkout: '', guests: 2, filters: [] })).toBe('');
    expect(
      travelQueryString({ checkin: '', checkout: '', guests: 2, filters: ['beachfront', 'x'] }),
    ).toBe('?pe-na-areia=1');
  });

  it('round-trips and drops invalid or reversed dates and out-of-range guests', () => {
    const query = {
      checkin: '2027-07-16',
      checkout: '2027-07-20',
      guests: 3,
      filters: ['pet', 'fireplace'],
      region: 'planalto',
      maxTotalReais: 3500,
      hostKind: 'pousada' as const,
    };
    expect(parseTravelQuery(new URLSearchParams(travelQueryString(query)))).toEqual(query);
    expect(
      parseTravelQuery(
        new URLSearchParams(
          'entrada=2027-07-20&saida=2027-07-16&hospedes=40&anunciante=x&regiao=A B',
        ),
      ),
    ).toEqual({
      checkin: '',
      checkout: '',
      guests: 2,
      filters: [],
      region: null,
      maxTotalReais: null,
      hostKind: null,
    });
    expect(
      parseTravelQuery(new URLSearchParams('entrada=2027-02-30&saida=2027-03-02')).checkin,
    ).toBe('');
  });
});

describe('travel search → API and analytics', () => {
  it('maps the URL to the API search, the total only with dates', () => {
    const q = parseTravelQuery(
      new URLSearchParams(
        'pet=1&lareira=1&casa-chale=1&ate=3500&anunciante=corretor&regiao=centro',
      ),
    );
    expect(toStaySearch(q)).toMatchObject({
      pets: true,
      houseOrChalet: true,
      amenities: ['fireplace'],
      hostKinds: ['broker'],
      region: 'centro',
      maxTotalCents: null,
    });
    expect(
      toStaySearch({ ...q, checkin: '2027-07-16', checkout: '2027-07-20' }).maxTotalCents,
    ).toBe(350_000);
    expect(filterKeys(q)).toBe('pet,fireplace,house_chalet,region,max_total,host_kind');
    expect(isPlainQuery(q)).toBe(false);
    expect(isPlainQuery(parseTravelQuery(new URLSearchParams('')))).toBe(true);
  });
});

describe('travel dates', () => {
  it('treats dates as calendar days in São Paulo', () => {
    expect(todayIso(new Date('2026-11-29T02:30:00Z'))).toBe('2026-11-28'); // 23h30 in SP
    expect(daysBetween('2026-12-27', '2027-01-02')).toBe(6);
    expect(isIsoDay('2027-07-16')).toBe(true);
    expect(isIsoDay('16/07/2027')).toBe(false);
  });

  it('formats windows like the board', () => {
    expect(formatRange('2026-12-27', '2027-01-02')).toBe('27/12/2026–02/01/2027');
    expect(formatRange('2027-02-05', '2027-02-10')).toBe('05–10/02/2027');
    expect(formatRange('2027-07-03', '2027-08-01')).toBe('03/07–01/08/2027');
  });
});
