/**
 * Travel search URLs, in the style of lib/search-params.ts:
 *
 * /viajar/rs/gramado/hospedagens?entrada=2027-07-16&saida=2027-07-20&hospedes=3&pet=1&lareira=1
 *   &casa-chale=1&ate=3500&anunciante=pousada&regiao=planalto
 *
 * Dates are calendar days (yyyy-mm-dd). Results pages with any of these params are noindex with
 * a canonical to the destination (TRAVEL_PLAN.md §5); page_view drops the dates (analytics).
 */
import { resultsPath, type StaySearch } from '@/lib/data/travel';
import { daysBetween, isIsoDay } from '@/lib/travel-dates';

/** Filter → query key ("1" when on). TripSearch shortcuts use the same names. */
export const TRAVEL_FILTER_KEYS = {
  pet: 'pet',
  beachfront: 'pe-na-areia',
  fireplace: 'lareira',
  breakfast: 'cafe',
  house_chalet: 'casa-chale',
} as const;
export type TravelFilter = keyof typeof TRAVEL_FILTER_KEYS;

/** ?anunciante= values (pt-BR in the URL) → host kinds in the API. */
export const HOST_KIND_PARAMS = {
  corretor: 'broker',
  pousada: 'inn_hotel',
  proprietario: 'owner',
  gestora: 'manager',
} as const;
export type HostKindParam = keyof typeof HOST_KIND_PARAMS;

export const MAX_GUESTS = 16;
export const DEFAULT_GUESTS = 2;

export type TravelQuery = {
  checkin: string;
  checkout: string;
  guests: number;
  filters: string[];
  region?: string | null;
  /** Total price ceiling in whole reais (?ate=3500). */
  maxTotalReais?: number | null;
  hostKind?: HostKindParam | null;
};

export function travelQueryString(query: TravelQuery): string {
  const { checkin, checkout, guests, filters } = query;
  const q = new URLSearchParams();
  if (checkin && checkout) {
    q.set('entrada', checkin);
    q.set('saida', checkout);
  }
  if (guests !== DEFAULT_GUESTS) q.set('hospedes', String(guests));
  for (const filter of filters) {
    const key = TRAVEL_FILTER_KEYS[filter as TravelFilter];
    if (key) q.set(key, '1');
  }
  if (query.maxTotalReais) q.set('ate', String(query.maxTotalReais));
  if (query.hostKind) q.set('anunciante', query.hostKind);
  if (query.region) q.set('regiao', query.region);
  const text = q.toString();
  return text ? `?${text}` : '';
}

export const travelResultsHref = (d: { state: string; slug: string }, query: TravelQuery) =>
  `${resultsPath(d)}${travelQueryString(query)}`;

/** Reads the query back; invalid or reversed dates are dropped (both or neither). */
export function parseTravelQuery(params: URLSearchParams): TravelQuery {
  const checkin = params.get('entrada');
  const checkout = params.get('saida');
  const validDates = isIsoDay(checkin) && isIsoDay(checkout) && daysBetween(checkin, checkout) > 0;
  const guests = Number(params.get('hospedes'));
  const max = Number(params.get('ate'));
  const host = params.get('anunciante');
  const region = params.get('regiao');
  return {
    checkin: validDates ? checkin : '',
    checkout: validDates ? checkout : '',
    guests:
      Number.isInteger(guests) && guests >= 1 && guests <= MAX_GUESTS ? guests : DEFAULT_GUESTS,
    filters: (Object.keys(TRAVEL_FILTER_KEYS) as TravelFilter[]).filter(
      (f) => params.get(TRAVEL_FILTER_KEYS[f]) === '1',
    ),
    region: region && /^[a-z0-9-]{1,80}$/.test(region) ? region : null,
    maxTotalReais: Number.isInteger(max) && max > 0 ? max : null,
    hostKind: host && host in HOST_KIND_PARAMS ? (host as HostKindParam) : null,
  };
}

/** Whether the URL narrows the destination's results (then: noindex, canonical to it). */
export const isPlainQuery = (q: TravelQuery) =>
  !q.checkin &&
  q.guests === DEFAULT_GUESTS &&
  !q.filters.length &&
  !q.region &&
  !q.maxTotalReais &&
  !q.hostKind;

/** The API search for a URL query. */
export function toStaySearch(q: TravelQuery): StaySearch {
  const amenities = (['fireplace', 'breakfast', 'beachfront'] as const).filter((f) =>
    q.filters.includes(f),
  );
  return {
    checkin: q.checkin || undefined,
    checkout: q.checkout || undefined,
    guests: q.guests,
    pets: q.filters.includes('pet'),
    houseOrChalet: q.filters.includes('house_chalet'),
    amenities,
    hostKinds: q.hostKind ? [HOST_KIND_PARAMS[q.hostKind]] : [],
    region: q.region,
    // The total only exists with dates.
    maxTotalCents: q.maxTotalReais && q.checkin ? q.maxTotalReais * 100 : null,
  };
}

/** GA4 `filters`: keys only, never values. */
export function filterKeys(q: TravelQuery): string {
  return [
    ...q.filters,
    ...(q.region ? ['region'] : []),
    ...(q.maxTotalReais ? ['max_total'] : []),
    ...(q.hostKind ? ['host_kind'] : []),
  ].join(',');
}
