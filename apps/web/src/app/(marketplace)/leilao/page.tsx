import type { Metadata } from 'next';
import { getTranslations } from 'next-intl/server';
import { Suspense } from 'react';

import { cityLabel } from '@/lib/bank-format';
import {
  bankCityPath,
  bankFiltersToQuery,
  bankListPath,
  parseBankFilters,
} from '@/lib/bank-search-params';
import { getBankCities, type BankCity } from '@/lib/data/bank-listings';
import { getCityIndex, isMarketCity } from '@/lib/data/market';
import { publicMetadata } from '@/lib/metadata';
import { BankListScreen, BankResultsLoading } from '@/screens/bank/BankListScreen';
import { BankResults } from '@/screens/bank/BankResults';
import { AuctionScreen } from '@/screens/marketplace/AuctionScreen';

export const revalidate = 3600;

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const toParams = (raw: Record<string, string | string[] | undefined>) =>
  new URLSearchParams(
    Object.entries(raw).flatMap(([k, v]) => (typeof v === 'string' ? [[k, v]] : [])),
  );

/** Null = the bank listings are off (API flag or live flag): keep the capture page (59, 60). */
async function cities(): Promise<BankCity[] | null> {
  return getBankCities().catch(() => null);
}

function nameOf(list: BankCity[], state: string, slug: string): string {
  const city = list.find((c) => c.slug === slug && c.state === state);
  return city ? cityLabel(city.name, city.slug) : cityLabel(slug.replace(/-/g, ' '), slug);
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const list = await cities();
  if (!list) {
    const t = await getTranslations('auction.meta');
    return publicMetadata({ title: t('title'), description: t('description'), path: '/leilao' });
  }
  const params = toParams(await searchParams);
  const filters = parseBankFilters(params);
  const t = await getTranslations('bankListings.meta');
  const canonical = bankCityPath(filters.state, filters.city);
  return publicMetadata({
    title: t('title', { city: nameOf(list, filters.state, filters.city) }),
    description: t('description'),
    path: canonical,
    // Filtered variants are not indexed; the city page is.
    noindex: bankListPath(filters) !== canonical,
  });
}

/**
 * Mockups 62, 63, 64 (listing) when the bank listings are on; mockups 59, 60 (capture only)
 * while they are off, so production does not change until BANK_LISTINGS_PUBLIC and the 'bank'
 * live area are switched on.
 */
export default async function Page({ searchParams }: Props) {
  const list = await cities();
  if (!list) return <AuctionScreen />;
  const filters = parseBankFilters(toParams(await searchParams));
  const cityName = nameOf(list, filters.state, filters.city);
  const index =
    filters.state === 'SP' && isMarketCity(filters.city)
      ? await getCityIndex(filters.city).catch(() => null)
      : null;
  const neighborhoods = (index?.neighborhoods ?? [])
    .map((n) => ({ slug: n.place.slug, name: n.place.name }))
    .sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'));
  const hood = neighborhoods.find((n) => n.slug === filters.neighborhood);
  return (
    <BankListScreen
      filters={filters}
      cityName={cityName}
      cities={list.map((c) => ({ state: c.state, slug: c.slug, label: cityLabel(c.name, c.slug) }))}
      neighborhoods={neighborhoods}
      alertRegions={hood ? `${hood.name}, ${cityName}` : cityName}
      results={
        <Suspense key={bankFiltersToQuery(filters)} fallback={<BankResultsLoading />}>
          <BankResults filters={filters} cityName={cityName} />
        </Suspense>
      }
    />
  );
}
