import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostOnboardingScreen } from '@/screens/travel-host/HostOnboardingScreen';

export async function generateMetadata() {
  const t = await getTranslations('travel.host.title');
  return { title: t('onboarding') };
}

/** docs/mockups/travel/08-hosts/host-onboarding-verification */
export default function Page() {
  if (!travelEnabled()) notFound();
  return <HostOnboardingScreen />;
}
