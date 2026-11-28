/**
 * Bank-owned properties (Imóveis da CAIXA). Server-side reads, three modes:
 *
 * - live ('bank' in NEXT_PUBLIC_LIVE, or NEXT_PUBLIC_USE_MOCKS=false): the public API, cached with
 *   BANK_TAG and revalidated hourly (the bank's list changes once a day). While the API keeps its
 *   public flag off (BANK_LISTINGS_PUBLIC=false) it answers 404 and the feature is OFF;
 * - development without the live flag: the fictitious export in mocks/bank-listings-demo.json
 *   (every record is_demo), filtered here the way the API filters;
 * - any other build (production with the area not live): OFF, so /leilao keeps the capture page.
 */
import type { components } from '@casvitta/api-client';

import { API_INTERNAL_URL } from '@/lib/api';
import { isLive } from '@/lib/live';
import demo from '@/mocks/bank-listings-demo.json';
import { DEMO_NOW } from '@/mocks/clock';

type Schemas = components['schemas'];
export type BankListingPage = Schemas['BankListingPage'];
export type BankListingCard = Schemas['BankListingCard'];
export type BankListingDetail = Schemas['BankListingDetail'];
export type BankCity = Schemas['BankCity'];
export type BankEstimate = Schemas['EstimateOut'];
export type BankHistoryItem = Schemas['HistoryItem'];
export type BankMarketSource = Schemas['MarketSourceOut'];
export type BankSaleEvent = Schemas['SaleEventOut'];
export type SaleModality = Schemas['SaleModality'];
export type BankPropertyType = Schemas['BankPropertyType'];
export type NoEstimateReason = NonNullable<BankListingCard['no_estimate_reason']>;
export type PriceVsEstimate = NonNullable<BankListingCard['price_vs_estimate']>;
export type BankSort = 'recent' | 'price' | 'date';

export const BANK_TAG = 'bank-listings';
export const BANK_REVALIDATE_SECONDS = 3600;
export const BANK_PAGE_SIZE = 24;
/** Part of every cached request URL; bump when the payload shape changes. */
const PAYLOAD_VERSION = 'bank1';

export type BankMode = 'live' | 'demo' | 'off';

export function bankMode(): BankMode {
  if (isLive('bank')) return 'live';
  return process.env.NODE_ENV === 'production' ? 'off' : 'demo';
}

/** "Now" for next/past auction steps: the demo clock with the demo data, else the real one. */
export function bankNow(): Date {
  return bankMode() === 'demo' ? new Date(DEMO_NOW) : new Date();
}

export type BankQuery = {
  state: string;
  city: string;
  neighborhood?: string | null;
  modality?: SaleModality | null;
  propertyType?: BankPropertyType | null;
  maxPriceCents?: number | null;
  financing?: boolean;
  fgts?: boolean;
  belowRange?: boolean;
  sort?: BankSort;
  limit?: number;
  offset?: number;
};

type Demo = {
  cities: BankCity[];
  lists: Record<string, BankListingPage>;
  details: Record<string, BankListingDetail>;
};
const DEMO = demo as unknown as Demo;

/** `path` relative to /v1/public/bank-listings. Null on 404 (public flag off, or not found). */
async function read<T>(path: string): Promise<T | null> {
  const separator = path.includes('?') ? '&' : '?';
  const response = await fetch(
    `${API_INTERNAL_URL}/v1/public/bank-listings${path}${separator}v=${PAYLOAD_VERSION}`,
    { next: { tags: [BANK_TAG], revalidate: BANK_REVALIDATE_SECONDS } },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`bank listings API ${response.status} for ${path}`);
  return (await response.json()) as T;
}

/** The city selector. Null means the feature is OFF. */
export async function getBankCities(): Promise<BankCity[] | null> {
  const mode = bankMode();
  if (mode === 'off') return null;
  if (mode === 'demo') return DEMO.cities;
  return read<BankCity[]>('/cities');
}

export function toApiQuery(query: BankQuery): string {
  const q = new URLSearchParams({ state: query.state.toUpperCase(), city: query.city });
  if (query.neighborhood) q.set('neighborhood', query.neighborhood);
  if (query.modality) q.set('modality', query.modality);
  if (query.propertyType) q.set('property_type', query.propertyType);
  if (query.maxPriceCents) q.set('max_price_cents', String(query.maxPriceCents));
  if (query.financing) q.set('financing', 'true');
  if (query.fgts) q.set('fgts', 'true');
  if (query.belowRange) q.set('below_range', 'true');
  if (query.sort && query.sort !== 'recent') q.set('sort', query.sort);
  q.set('limit', String(query.limit ?? BANK_PAGE_SIZE));
  if (query.offset) q.set('offset', String(query.offset));
  return q.toString();
}

/**
 * One page of a city's listings. Null when the feature is OFF or the neighborhood slug does not
 * exist (the API answers 404 for both).
 */
export async function getBankListings(query: BankQuery): Promise<BankListingPage | null> {
  const mode = bankMode();
  if (mode === 'off') return null;
  if (mode === 'demo') return filterDemo(query);
  return read<BankListingPage>(`?${toApiQuery(query)}`);
}

export async function getBankListing(
  source: string,
  externalId: string,
): Promise<BankListingDetail | null> {
  const mode = bankMode();
  if (mode === 'off') return null;
  if (mode === 'demo') return DEMO.details[`${source}/${externalId}`] ?? null;
  return read<BankListingDetail>(
    `/${encodeURIComponent(source)}/${encodeURIComponent(externalId)}`,
  );
}

/** Mirrors apps/api bank_listings.service.list_public over the demo export. */
export function filterDemo(query: BankQuery, data: Demo = DEMO): BankListingPage {
  const key = `${query.state.toUpperCase()}/${query.city}`;
  const all = data.lists[key];
  if (!all) {
    return {
      items: [],
      total: 0,
      modality_counts: [],
      list_generated_on: Object.values(data.lists)[0]?.list_generated_on ?? null,
      estimates_available: false,
      market_source: null,
    };
  }
  const detail = (item: BankListingCard) => data.details[`${item.source}/${item.external_id}`];
  const filtered = all.items.filter(
    (item) =>
      item.status === 'active' &&
      (!query.neighborhood || item.neighborhood?.slug === query.neighborhood) &&
      (!query.propertyType || item.property_type === query.propertyType) &&
      (!query.maxPriceCents || item.list_price_cents <= query.maxPriceCents) &&
      (!query.financing || item.financing_accepted === true) &&
      (!query.fgts || detail(item)?.accepts_fgts === true) &&
      (!query.belowRange || item.price_vs_estimate === 'below_range'),
  );
  const counts = new Map<string, number>();
  for (const item of filtered) counts.set(item.modality, (counts.get(item.modality) ?? 0) + 1);
  const modality_counts = [...counts]
    .map(([k, count]) => ({ key: k, count }))
    .sort((a, b) => b.count - a.count);
  const matching = filtered.filter((item) => !query.modality || item.modality === query.modality);
  const sort = query.sort ?? 'recent';
  const byId = (a: BankListingCard, b: BankListingCard) =>
    a.external_id.localeCompare(b.external_id);
  const firstSeen = (item: BankListingCard) => detail(item)?.first_seen_on ?? '';
  const sorted = [...matching].sort((a, b) => {
    if (sort === 'price') return a.list_price_cents - b.list_price_cents || byId(a, b);
    if (sort === 'date') {
      const da = a.next_event?.starts_at;
      const db = b.next_event?.starts_at;
      if (da && db && da !== db) return da < db ? -1 : 1;
      if (da && !db) return -1;
      if (!da && db) return 1;
      return byId(a, b);
    }
    return firstSeen(b).localeCompare(firstSeen(a)) || byId(a, b);
  });
  const offset = query.offset ?? 0;
  return {
    ...all,
    items: sorted.slice(offset, offset + (query.limit ?? BANK_PAGE_SIZE)),
    total: matching.length,
    modality_counts,
  };
}
