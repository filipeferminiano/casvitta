import type { Metadata } from 'next';
import { permanentRedirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { getBankTab } from '@/lib/data/bank-tab';
import { getCityIndex } from '@/lib/data/market';
import { searchListings } from '@/lib/data/marketplace';
import { onlyPlaceFilter, seoListingsPath } from '@/lib/listings-canonical';
import { parseFilters } from '@/lib/search-params';
import { NAV_CITY } from '@/lib/site-nav';
import { SearchSourceTabs } from '@/screens/bank/SearchSourceTabs';
import { SearchScreen } from '@/screens/marketplace/SearchScreen';

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const toParams = (raw: Record<string, string | string[] | undefined>) =>
  new URLSearchParams(
    Object.entries(raw).flatMap(([k, v]) => (typeof v === 'string' ? [[k, v]] : [])),
  );

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const t = await getTranslations('search');
  const filters = parseFilters(toParams(await searchParams), 'sale');
  const place = filters.where?.split(',')[0]?.trim();
  return {
    title: t('metaTitle', {
      transaction: 'sale',
      place: place ?? '',
      hasPlace: String(Boolean(place)),
    }),
    alternates: { canonical: (await seoListingsPath('sale', filters.where)) ?? '/comprar' },
    // Filtered variants of the search are not indexed; the clean SEO URL is.
    ...([...toParams(await searchParams).keys()].length
      ? { robots: { index: false, follow: true } }
      : {}),
  };
}

/** Mockup 53: results list + map for sale. */
export default async function Page({ searchParams }: Props) {
  const params = toParams(await searchParams);
  const seo = await seoListingsPath('sale', params.get('onde'));
  if (seo && onlyPlaceFilter(params)) permanentRedirect(seo);
  const filters = parseFilters(toParams(await searchParams), 'sale');
  const results = searchListings(filters);
  const bankTab = await bankTabFor(filters.where);
  return (
    <SearchScreen
      filters={filters}
      results={results}
      sourceTabs={
        bankTab ? (
          <SearchSourceTabs
            brokersCount={results.length}
            caixaCount={bankTab.count}
            caixaHref={bankTab.href}
          />
        ) : null
      }
    />
  );
}

const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();

/**
 * Mockup 69, option B: "Imóveis da CAIXA" as a separate tab for the same place (São Paulo, or
 * the neighborhood typed in "onde" when it is one of ours). Hidden while the feature is off.
 */
async function bankTabFor(where: string | null) {
  const place = where?.split(',')[0];
  const index = place ? await getCityIndex(NAV_CITY).catch(() => null) : null;
  const hood = place
    ? index?.neighborhoods.find((n) => fold(n.place.name) === fold(place))?.place.slug
    : null;
  return getBankTab('SP', NAV_CITY, hood ?? null);
}
