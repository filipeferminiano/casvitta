import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { destinationPath, getTravelHome, resultsPath, searchStays } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { todayIso } from '@/lib/travel-dates';
import { isPlainQuery, parseTravelQuery, toStaySearch } from '@/lib/travel-search-params';
import { ResultsScreen } from '@/screens/travel/ResultsScreen';
import { TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

type Props = {
  params: Promise<{ uf: string; cidade: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

async function load({ params, searchParams }: Props) {
  const { uf, cidade } = await params;
  if (!/^[a-z]{2}$/.test(uf)) return null;
  const raw = await searchParams;
  const query = parseTravelQuery(
    new URLSearchParams(
      Object.entries(raw).flatMap(([k, v]) => (typeof v === 'string' ? [[k, v]] : [])),
    ),
  );
  // Past check-ins are dropped rather than failing the page.
  if (query.checkin && query.checkin < todayIso()) {
    query.checkin = '';
    query.checkout = '';
  }
  const results = await searchStays(uf, cidade, toStaySearch(query)).catch(() => null);
  return results ? { results, query } : null;
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const loaded = await load(props);
  if (!loaded) return {};
  const { results, query } = loaded;
  const t = await getTranslations('travel.results');
  const d = results.destination;
  const plain = isPlainQuery(query);
  return publicMetadata({
    title: t('metaTitle', { name: d.name }),
    description: t('metaDescription', { name: d.name }),
    // Dates and filters: noindex, canonical to the destination (TRAVEL_PLAN.md §5).
    path: plain ? resultsPath(d) : destinationPath(d),
    absoluteTitle: true,
    noindex: !plain || !results.indexable,
  });
}

/** Hospedagens em [cidade] (docs/mockups/travel/04-results). */
export default async function ResultsPage(props: Props) {
  const loaded = await load(props);
  if (!loaded) notFound();
  const t = await getTranslations('travel.crumbs');
  const d = loaded.results.destination;
  const home = await getTravelHome().catch(() => null);
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('travel'), path: '/viajar' },
          { name: d.name, path: destinationPath(d) },
          { name: t('results'), path: resultsPath(d) },
        ]}
      />
      <ResultsScreen results={loaded.results} query={loaded.query} home={home} today={todayIso()} />
    </>
  );
}
