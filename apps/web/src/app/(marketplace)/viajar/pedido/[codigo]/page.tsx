import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { getRequestSummary } from '@/lib/data/travel';
import { RequestSentScreen } from '@/screens/travel/RequestSentScreen';

type Props = { params: Promise<{ codigo: string }> };

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations('travel.request');
  // A request is private to whoever has the code: never indexed.
  return { title: { absolute: t('metaTitle') }, robots: { index: false, follow: false } };
}

/** Pedido enviado (AF4 without payment). */
export default async function RequestPage({ params }: Props) {
  const { codigo } = await params;
  if (!/^VP-[A-Z0-9]{4,10}$/i.test(codigo)) notFound();
  const request = await getRequestSummary(codigo.toUpperCase()).catch(() => null);
  if (!request) notFound();
  return <RequestSentScreen request={request} />;
}
