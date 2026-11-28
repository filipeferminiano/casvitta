/**
 * Casvitta Viagens (docs/plans/TRAVEL_PLAN.md). Server-side reads from the public API:
 *
 * - live ('travel' in NEXT_PUBLIC_LIVE, NEXT_PUBLIC_USE_MOCKS=false, or any development build):
 *   the API. While the API keeps TRAVEL_PUBLIC off it answers 404 and the pages 404 too. Locally,
 *   run the API with TRAVEL_PUBLIC=true TRAVEL_INCLUDE_DEMO=true after
 *   `uv run python -m app.scripts.seed_travel_demo`;
 * - production builds without the live area: OFF. No "Viajar" in the menus, /viajar* answers 404.
 *
 * Pages without query (home, destination, stay without dates) are cached with TRAVEL_TAG; searches
 * with dates or filters are read fresh.
 */
import type { components } from '@casvitta/api-client';

import { API_INTERNAL_URL } from '@/lib/api';
import { isLive } from '@/lib/live';

type Schemas = components['schemas'];
export type TravelHome = Schemas['TravelHome'];
export type DestinationCard = Schemas['DestinationCard'];
export type PeakDateOut = Schemas['PeakDateOut'];
export type DestinationKind = Schemas['DestinationKind'];
export type MacroRegion = Schemas['MacroRegion'];
export type DestinationPage = Schemas['DestinationPage'];
export type DestinationRef = Schemas['DestinationRef'];
export type StayResults = Schemas['StayResults'];
export type StayCardData = Schemas['StayCard'];
export type StayDetail = Schemas['StayDetail'];
export type QuoteOut = Schemas['QuoteOut'];
export type QuoteProblem = Schemas['QuoteProblem'];
export type PeakDatePage = Schemas['PeakDatePage'];
export type PeakStayItem = Schemas['PeakStayItem'];
export type RequestSummary = Schemas['RequestSummary'];
export type StayRequestIn = Schemas['StayRequestIn'];
export type StayRequestOut = Schemas['StayRequestOut'];
export type TravelSitemap = Schemas['TravelSitemap'];
export type HostKind = Schemas['HostKind'];
export type SourceKind = StayCardData['host']['source_kind'];

export const TRAVEL_TAG = 'travel';
export const TRAVEL_REVALIDATE_SECONDS = 900;
/** Part of every cached request URL; bump when the payload shape changes. */
const PAYLOAD_VERSION = 'travel2';

export type TravelMode = 'live' | 'off';

export function travelMode(): TravelMode {
  if (isLive('travel') || process.env.NODE_ENV !== 'production') return 'live';
  return 'off';
}

/**
 * `path` relative to /v1/public/travel. Null on 404 (public flag off, or not found). `fresh`
 * skips the cache (searches with dates, filters or guests).
 */
async function read<T>(path: string, { fresh = false } = {}): Promise<T | null> {
  if (travelMode() === 'off') return null;
  const separator = path.includes('?') ? '&' : '?';
  const response = await fetch(
    `${API_INTERNAL_URL}/v1/public/travel${path}${separator}v=${PAYLOAD_VERSION}`,
    fresh
      ? { cache: 'no-store' }
      : { next: { tags: [TRAVEL_TAG], revalidate: TRAVEL_REVALIDATE_SECONDS } },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`travel API ${response.status} for ${path}`);
  return (await response.json()) as T;
}

const query = (params: Record<string, string | number | boolean | string[] | null | undefined>) => {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === false || value === '') continue;
    if (Array.isArray(value)) value.forEach((v) => q.append(key, v));
    else q.set(key, String(value));
  }
  const text = q.toString();
  return text ? `?${text}` : '';
};

/** The /viajar payload. Null means travel is OFF. */
export const getTravelHome = () => read<TravelHome>('/home');

export const getDestinationPage = (state: string, slug: string) =>
  read<DestinationPage>(`/destinations/${state}/${slug}`);

export type StaySearch = {
  checkin?: string;
  checkout?: string;
  guests?: number;
  maxTotalCents?: number | null;
  houseOrChalet?: boolean;
  pets?: boolean;
  amenities?: string[];
  hostKinds?: string[];
  region?: string | null;
};

export function searchStays(state: string, slug: string, s: StaySearch) {
  const q = query({
    checkin: s.checkin,
    checkout: s.checkout,
    guests: s.guests && s.guests !== 2 ? s.guests : null,
    max_total_cents: s.maxTotalCents ?? null,
    house_or_chalet: s.houseOrChalet,
    pets: s.pets,
    amenity: s.amenities,
    host_kind: s.hostKinds,
    region: s.region,
  });
  return read<StayResults>(`/destinations/${state}/${slug}/stays${q}`, { fresh: q !== '' });
}

export const getPeakPage = (state: string, slug: string, key: string) =>
  read<PeakDatePage>(`/destinations/${state}/${slug}/peak/${key}`);

export function getStay(code: string, s: { checkin?: string; checkout?: string; guests?: number }) {
  const q = query({
    checkin: s.checkin,
    checkout: s.checkout,
    guests: s.guests && s.guests !== 2 ? s.guests : null,
  });
  return read<StayDetail>(`/stays/${code}${q}`, { fresh: q !== '' });
}

export const getRequestSummary = (code: string) =>
  read<RequestSummary>(`/requests/${code}`, { fresh: true });

export const getTravelSitemap = () => read<TravelSitemap>('/sitemap');

/**
 * Whether "Viajar" shows in the menus. Decided at build time by the live area alone, so the
 * marketplace layout makes no extra request (and keeps its cache time): production adds 'travel'
 * to NEXT_PUBLIC_LIVE at launch, together with TRAVEL_PUBLIC on the API.
 */
export function travelEnabled(): boolean {
  return travelMode() !== 'off';
}

/** Route of a destination: /viajar/{uf}/{cidade} with the UF in lower case. */
export const destinationPath = (d: { state: string; slug: string }) =>
  `/viajar/${d.state.toLowerCase()}/${d.slug}`;

export const resultsPath = (d: { state: string; slug: string }) =>
  `${destinationPath(d)}/hospedagens`;

export const peakPath = (d: { state: string; slug: string }, key: string) =>
  `${destinationPath(d)}/${key}`;

export const stayPath = (code: string) => `/viajar/hospedagem/${code}`;

export const requestPath = (code: string) => `/viajar/pedido/${code}`;
