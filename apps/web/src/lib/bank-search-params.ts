/**
 * /leilao filters <-> URL (pt-BR keys and values, so links are readable and shareable):
 * /leilao?uf=sp&cidade=sao-paulo&bairro=vila-mariana&modalidade=leilao-sfi&tipo=apartamento
 *   &ate=500000&financiamento=1&fgts=1&abaixo=1&ordem=menor-preco&pagina=2
 */
import {
  BANK_PAGE_SIZE,
  type BankPropertyType,
  type BankQuery,
  type BankSort,
  type SaleModality,
} from '@/lib/data/bank-listings';

export const DEFAULT_BANK_CITY = { state: 'SP', city: 'sao-paulo' } as const;

export const MODALITY_PARAM: Record<Exclude<SaleModality, 'other'>, string> = {
  auction_sfi: 'leilao-sfi',
  open_bid: 'licitacao-aberta',
  direct_online: 'venda-direta-online',
  online: 'venda-online',
};
export const TYPE_PARAM: Record<BankPropertyType, string> = {
  apartment: 'apartamento',
  house: 'casa',
  land: 'terreno',
  commercial: 'comercial',
  rural: 'rural',
  other: 'outro',
};
const SORT_PARAM: Record<BankSort, string> = {
  recent: 'recentes',
  price: 'menor-preco',
  date: 'data-do-leilao',
};
/** "Valor" options, in reais. */
export const BANK_PRICE_OPTIONS = [200_000, 300_000, 500_000, 800_000, 1_000_000] as const;

const invert = <K extends string>(map: Record<K, string>) =>
  Object.fromEntries(Object.entries(map).map(([k, v]) => [v, k])) as Record<string, K>;
const MODALITY_FROM = invert(MODALITY_PARAM);
const TYPE_FROM = invert(TYPE_PARAM);
const SORT_FROM = invert(SORT_PARAM);

export type BankFilters = {
  state: string;
  city: string;
  neighborhood: string | null;
  modality: Exclude<SaleModality, 'other'> | null;
  propertyType: BankPropertyType | null;
  /** Integer cents. */
  maxPriceCents: number | null;
  financing: boolean;
  fgts: boolean;
  belowRange: boolean;
  sort: BankSort;
  /** 1-based. */
  page: number;
};

type ParamsLike = { get(key: string): string | null };

const SLUG = /^[a-z0-9-]{2,80}$/;

export function parseBankFilters(params: ParamsLike): BankFilters {
  const positive = (key: string) => {
    const n = Number(params.get(key));
    return Number.isFinite(n) && n > 0 ? Math.floor(n) : null;
  };
  const slug = (key: string) => {
    const value = params.get(key)?.trim().toLowerCase() ?? '';
    return SLUG.test(value) ? value : null;
  };
  const uf = params.get('uf')?.trim().toUpperCase() ?? '';
  const city = slug('cidade');
  const maxReais = positive('ate');
  return {
    state: /^[A-Z]{2}$/.test(uf) ? uf : DEFAULT_BANK_CITY.state,
    city: city ?? DEFAULT_BANK_CITY.city,
    neighborhood: slug('bairro'),
    modality: MODALITY_FROM[params.get('modalidade') ?? ''] ?? null,
    propertyType: TYPE_FROM[params.get('tipo') ?? ''] ?? null,
    maxPriceCents: maxReais ? maxReais * 100 : null,
    financing: params.get('financiamento') === '1',
    fgts: params.get('fgts') === '1',
    belowRange: params.get('abaixo') === '1',
    sort: SORT_FROM[params.get('ordem') ?? ''] ?? 'recent',
    page: Math.min(positive('pagina') ?? 1, 400),
  };
}

export function bankFiltersToQuery(filters: BankFilters): string {
  const q = new URLSearchParams();
  const isDefaultCity =
    filters.state === DEFAULT_BANK_CITY.state && filters.city === DEFAULT_BANK_CITY.city;
  if (!isDefaultCity) {
    q.set('uf', filters.state.toLowerCase());
    q.set('cidade', filters.city);
  }
  if (filters.neighborhood) q.set('bairro', filters.neighborhood);
  if (filters.modality) q.set('modalidade', MODALITY_PARAM[filters.modality]);
  if (filters.propertyType) q.set('tipo', TYPE_PARAM[filters.propertyType]);
  if (filters.maxPriceCents) q.set('ate', String(Math.round(filters.maxPriceCents / 100)));
  if (filters.financing) q.set('financiamento', '1');
  if (filters.fgts) q.set('fgts', '1');
  if (filters.belowRange) q.set('abaixo', '1');
  if (filters.sort !== 'recent') q.set('ordem', SORT_PARAM[filters.sort]);
  if (filters.page > 1) q.set('pagina', String(filters.page));
  return q.toString();
}

export function bankListPath(filters: BankFilters): string {
  const query = bankFiltersToQuery(filters);
  return `/leilao${query ? `?${query}` : ''}`;
}

/** Same filters with a patch; any change other than the page goes back to page 1. */
export function withBankFilters(filters: BankFilters, patch: Partial<BankFilters>): string {
  return bankListPath({ ...filters, page: 1, ...patch });
}

export const EMPTY_BANK_FILTERS: BankFilters = {
  ...DEFAULT_BANK_CITY,
  neighborhood: null,
  modality: null,
  propertyType: null,
  maxPriceCents: null,
  financing: false,
  fgts: false,
  belowRange: false,
  sort: 'recent',
  page: 1,
};

/** Link to a city's (or neighborhood's) listings, e.g. from the price pages and the search. */
export function bankCityPath(state: string, city: string, neighborhood?: string | null): string {
  return bankListPath({
    ...EMPTY_BANK_FILTERS,
    state: state.toUpperCase(),
    city,
    neighborhood: neighborhood ?? null,
  });
}

export function toBankQuery(filters: BankFilters): BankQuery {
  return {
    state: filters.state,
    city: filters.city,
    neighborhood: filters.neighborhood,
    modality: filters.modality,
    propertyType: filters.propertyType,
    maxPriceCents: filters.maxPriceCents,
    financing: filters.financing,
    fgts: filters.fgts,
    belowRange: filters.belowRange,
    sort: filters.sort,
    limit: BANK_PAGE_SIZE,
    offset: (filters.page - 1) * BANK_PAGE_SIZE,
  };
}

export function hasNarrowingFilters(filters: BankFilters): boolean {
  return Boolean(
    filters.neighborhood ||
    filters.modality ||
    filters.propertyType ||
    filters.maxPriceCents ||
    filters.financing ||
    filters.fgts ||
    filters.belowRange,
  );
}

export const bankDetailPath = (source: string, externalId: string) =>
  `/leilao/${encodeURIComponent(source)}/${encodeURIComponent(externalId)}`;

/** Analytics id of a bank listing ("caixa-1444400002"): the bank's public number, no personal data. */
export function bankItemId(listing: { source: string; external_id: string }): string {
  return `${listing.source}-${listing.external_id}`;
}

/** Active filters as a short comma list for analytics ("type,max_price,fgts"), never values. */
export function bankFilterKeys(filters: BankFilters): string {
  return [
    filters.propertyType ? 'type' : null,
    filters.maxPriceCents ? 'max_price' : null,
    filters.financing ? 'financing' : null,
    filters.fgts ? 'fgts' : null,
    filters.belowRange ? 'below_range' : null,
    filters.sort !== 'recent' ? `sort_${filters.sort}` : null,
  ]
    .filter(Boolean)
    .join(',');
}
