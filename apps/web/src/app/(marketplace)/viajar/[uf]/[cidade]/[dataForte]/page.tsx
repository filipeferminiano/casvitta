import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { destinationPath, getPeakPage, peakPath } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { dayMonth } from '@/screens/travel/travel-format';
import { PeakScreen, peakYearLabel } from '@/screens/travel/PeakScreen';
import { TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

export const revalidate = 900;

type Props = { params: Promise<{ uf: string; cidade: string; dataForte: string }> };

async function load({ params }: Props) {
  const { uf, cidade, dataForte } = await params;
  if (!/^[a-z]{2}$/.test(uf) || !/^[a-z0-9-]{2,40}$/.test(dataForte)) return null;
  return getPeakPage(uf, cidade, dataForte).catch(() => null);
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const page = await load(props);
  if (!page) return {};
  const t = await getTranslations('travel.peak');
  const d = page.destination;
  return publicMetadata({
    title: t('metaTitle', { peak: page.peak.name, year: peakYearLabel(page.peak), name: d.name }),
    description: t('metaDescription', {
      name: d.name,
      start: dayMonth(page.peak.starts_on),
      end: dayMonth(page.peak.ends_on),
    }),
    path: peakPath(d, page.peak.key),
    absoluteTitle: true,
    noindex: !page.indexable,
  });
}

/** [data forte] em [cidade] (docs/mockups/travel/04-results/peak-dates). */
export default async function PeakDatePage(props: Props) {
  const page = await load(props);
  if (!page) notFound();
  const t = await getTranslations('travel.crumbs');
  const d = page.destination;
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('travel'), path: '/viajar' },
          { name: d.name, path: destinationPath(d) },
          { name: page.peak.name, path: peakPath(d, page.peak.key) },
        ]}
      />
      <PeakScreen page={page} />
    </>
  );
}
