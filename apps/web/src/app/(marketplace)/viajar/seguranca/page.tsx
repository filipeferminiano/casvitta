import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { SafetyScreen } from '@/screens/travel/SafetyScreen';
import { TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations('travel.safety');
  return publicMetadata({
    title: t('metaTitle'),
    description: t('metaDescription'),
    path: '/viajar/seguranca',
    absoluteTitle: true,
  });
}

/** Como alugar temporada sem cair em golpe (docs/mockups/travel/10-trust). */
export default async function SafetyPage() {
  if (!travelEnabled()) notFound();
  const t = await getTranslations('travel.crumbs');
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('home'), path: '/' },
          { name: t('travel'), path: '/viajar' },
          { name: t('safety'), path: '/viajar/seguranca' },
        ]}
      />
      <SafetyScreen />
    </>
  );
}
