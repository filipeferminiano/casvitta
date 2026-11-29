import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostSyncScreen } from '@/screens/travel-host/HostSyncScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('sync') };
}

/** Sincronizar calendários (docs/mockups/travel/09-host-calendar/ical-sync). */
export default async function Page({ params }: { params: Promise<{ codigo: string }> }) {
  if (!travelEnabled()) notFound();
  const { codigo } = await params;
  if (!/^CV-[A-Z0-9]{2,10}$/i.test(codigo)) notFound();
  return <HostSyncScreen code={codigo.toUpperCase()} />;
}
