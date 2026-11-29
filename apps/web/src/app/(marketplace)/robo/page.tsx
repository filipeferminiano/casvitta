import type { Metadata } from 'next';
import { getTranslations } from 'next-intl/server';

import { COMPANY } from '@/config/site';
import { publicMetadata } from '@/lib/metadata';
import { RobotScreen } from '@/screens/marketplace/RobotScreen';

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations('marketplace.robot.meta');
  return publicMetadata({ title: t('title'), description: t('description'), path: '/robo' });
}

/** The page named in CasvittaBot's user agent (no mockup: a plain text page). */
export default function Page() {
  return <RobotScreen contactEmail={COMPANY.robotContactEmail} />;
}
