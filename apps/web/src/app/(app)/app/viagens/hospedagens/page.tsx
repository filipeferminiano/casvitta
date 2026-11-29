import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostStaysScreen } from '@/screens/travel-host/HostStaysScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('stays') };
}

/** Viagens › Hospedagens. */
export default function Page() {
  if (!travelEnabled()) notFound();
  return <HostStaysScreen />;
}
