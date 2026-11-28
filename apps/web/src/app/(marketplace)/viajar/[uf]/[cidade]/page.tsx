import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { destinationPath, getDestinationPage, getTravelHome } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { todayIso } from '@/lib/travel-dates';
import { DestinationScreen } from '@/screens/travel/DestinationScreen';
import { TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

export const revalidate = 900;

type Props = { params: Promise<{ uf: string; cidade: string }> };

async function load({ params }: Props) {
  const { uf, cidade } = await params;
  if (!/^[a-z]{2}$/.test(uf)) return null;
  return getDestinationPage(uf, cidade).catch(() => null);
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const page = await load(props);
  if (!page) return {};
  const t = await getTranslations('travel.destination');
  const d = page.destination;
  return publicMetadata({
    title: t(d.kind === 'praia' ? 'metaTitleBeach' : 'metaTitle', { name: d.name }),
    description: t('metaDescription', { name: d.name }),
    path: destinationPath(d),
    absoluteTitle: true,
    // Live and useful either way; indexed only with enough verified stays.
    noindex: !page.indexable,
  });
}

/** Onde ficar em [cidade] (docs/mockups/travel/03-destination). */
export default async function DestinationPage(props: Props) {
  const page = await load(props);
  if (!page) notFound();
  const t = await getTranslations('travel.crumbs');
  const home = await getTravelHome().catch(() => null);
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('home'), path: '/' },
          { name: t('travel'), path: '/viajar' },
          { name: page.destination.name, path: destinationPath(page.destination) },
        ]}
      />
      <DestinationScreen page={page} home={home} today={todayIso()} />
    </>
  );
}
