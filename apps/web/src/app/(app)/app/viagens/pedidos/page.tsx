import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostRequestsScreen } from '@/screens/travel-host/HostRequestsScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('requests') };
}

/** docs/mockups/travel/09-host-calendar/booking-requests */
export default function Page() {
  if (!travelEnabled()) notFound();
  return <HostRequestsScreen />;
}
