/**
 * Travel search URLs, in the style of lib/search-params.ts:
 *
 * /viajar/rs/gramado/hospedagens?entrada=2027-07-16&saida=2027-07-20&hospedes=3&pet=1&pe-na-areia=1
 *
 * Dates are calendar days (yyyy-mm-dd). Results pages with any of these params are noindex with
 * a canonical to the destination (TRAVEL_PLAN.md §5); page_view drops the dates (analytics).
 */
import { resultsPath } from '@/lib/data/travel';
import { daysBetween, isIsoDay } from '@/lib/travel-dates';

/** TripSearch filter shortcut → query key. */
export const TRAVEL_FILTER_KEYS = { pet: 'pet', beachfront: 'pe-na-areia' } as const;
export type TravelFilter = keyof typeof TRAVEL_FILTER_KEYS;

export const MAX_GUESTS = 16;
const DEFAULT_GUESTS = 2;

export type TravelQuery = {
  checkin: string;
  checkout: string;
  guests: number;
  filters: string[];
};

export function travelQueryString({ checkin, checkout, guests, filters }: TravelQuery): string {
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
  return {
    checkin: validDates ? checkin : '',
    checkout: validDates ? checkout : '',
    guests:
      Number.isInteger(guests) && guests >= 1 && guests <= MAX_GUESTS ? guests : DEFAULT_GUESTS,
    filters: (Object.keys(TRAVEL_FILTER_KEYS) as TravelFilter[]).filter(
      (f) => params.get(TRAVEL_FILTER_KEYS[f]) === '1',
    ),
  };
}
