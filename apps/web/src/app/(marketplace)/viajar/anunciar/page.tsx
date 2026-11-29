import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { HostsLandingScreen } from '@/screens/travel/HostsLandingScreen';
import { TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations('travel.hosts');
  return publicMetadata({
    title: t('metaTitle'),
    description: t('metaDescription'),
    path: '/viajar/anunciar',
    absoluteTitle: true,
  });
}

/** Para anfitriões (docs/mockups/travel/08-hosts/hosts-landing). */
export default async function HostsLandingPage() {
  if (!travelEnabled()) notFound();
  const t = await getTranslations('travel');
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('crumbs.home'), path: '/' },
          { name: t('crumbs.travel'), path: '/viajar' },
          { name: t('hosts.eyebrow'), path: '/viajar/anunciar' },
        ]}
      />
      <HostsLandingScreen />
    </>
  );
}
