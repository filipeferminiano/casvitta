import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { getTravelHome, type DestinationKind } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { todayIso } from '@/lib/travel-dates';
import { TravelHomeScreen } from '@/screens/travel/TravelHomeScreen';

export const revalidate = 900;

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const KINDS = new Set<DestinationKind>(['praia', 'serra', 'campo', 'cidade']);

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const t = await getTranslations('travel.meta');
  const { tipo } = await searchParams;
  return publicMetadata({
    title: t('homeTitle'),
    description: t('homeDescription'),
    path: '/viajar',
    absoluteTitle: true,
    // The trip-type filter only narrows the destination list: canonical is /viajar.
    noindex: typeof tipo === 'string',
  });
}

/** Casvitta Viagens home (docs/mockups/travel/02-travel-home). 404 while travel is OFF. */
export default async function TravelHomePage({ searchParams }: Props) {
  const home = await getTravelHome().catch(() => null);
  if (!home) notFound();
  const { tipo } = await searchParams;
  const kind =
    typeof tipo === 'string' && KINDS.has(tipo as DestinationKind)
      ? (tipo as DestinationKind)
      : null;
  return <TravelHomeScreen home={home} today={todayIso()} kind={kind} />;
}
