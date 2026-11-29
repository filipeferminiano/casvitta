import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostDashboardScreen } from '@/screens/travel-host/HostDashboardScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('dashboard') };
}

/** Viagens › Painel (docs/mockups/travel/08-hosts/host-dashboard). */
export default function Page() {
  if (!travelEnabled()) notFound();
  return <HostDashboardScreen />;
}
