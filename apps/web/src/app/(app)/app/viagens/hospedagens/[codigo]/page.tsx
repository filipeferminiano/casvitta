import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { todayIso } from '@/lib/travel-dates';
import { HostStayScreen } from '@/screens/travel-host/HostStayScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('stay') };
}

/** Temporada · calendário e preços (docs/mockups/travel/09-host-calendar/calendar-and-prices). */
export default async function Page({ params }: { params: Promise<{ codigo: string }> }) {
  if (!travelEnabled()) notFound();
  const { codigo } = await params;
  if (!/^CV-[A-Z0-9]{2,10}$/i.test(codigo)) notFound();
  return <HostStayScreen code={codigo.toUpperCase()} today={todayIso()} />;
}
