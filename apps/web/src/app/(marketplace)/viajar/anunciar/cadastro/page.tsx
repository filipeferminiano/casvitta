import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { travelEnabled } from '@/lib/data/travel';
import { HostSignupScreen } from '@/screens/travel/HostSignupScreen';

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations('travel.hostSignup');
  return { title: { absolute: t('metaTitle') }, robots: { index: false, follow: true } };
}

/** Host sign-up, step "Conta" (VG10); the rest continues signed in on the app host. */
export default async function HostSignupPage() {
  if (!travelEnabled()) notFound();
  const t = await getTranslations('travel.hostSignup');
  return (
    <div className="mx-auto flex w-full max-w-md flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-2">
        <p className="type-eyebrow text-action">{t('eyebrow')}</p>
        <h1 className="type-display-l">{t('title')}</h1>
        <p className="type-body text-fg-strong">{t('lead')}</p>
      </header>
      <HostSignupScreen />
    </div>
  );
}
