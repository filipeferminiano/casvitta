import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { destinationPath, getStay, stayPath } from '@/lib/data/travel';
import { publicMetadata } from '@/lib/metadata';
import { todayIso } from '@/lib/travel-dates';
import { parseTravelQuery } from '@/lib/travel-search-params';
import { JsonLd } from '@/screens/market/MarketJsonLd';
import { StayScreen } from '@/screens/travel/StayScreen';
import { stayJsonLd, TravelBreadcrumbs } from '@/screens/travel/TravelJsonLd';

type Props = {
  params: Promise<{ codigo: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

async function load({ params, searchParams }: Props) {
  const { codigo } = await params;
  if (!/^CV-[A-Z0-9]{2,10}$/i.test(codigo)) return null;
  const raw = await searchParams;
  const query = parseTravelQuery(
    new URLSearchParams(
      Object.entries(raw).flatMap(([k, v]) => (typeof v === 'string' ? [[k, v]] : [])),
    ),
  );
  const dated = query.checkin && query.checkin >= todayIso();
  const stay = await getStay(codigo.toUpperCase(), {
    checkin: dated ? query.checkin : undefined,
    checkout: dated ? query.checkout : undefined,
    guests: query.guests,
  }).catch(() => null);
  return stay ? { stay, guests: query.guests } : null;
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const loaded = await load(props);
  if (!loaded) return {};
  const { stay } = loaded;
  const t = await getTranslations('travel.stay');
  const card = stay.card;
  return publicMetadata({
    title: t('metaTitle', { title: card.title, code: card.code }),
    description: t('metaDescription', {
      title: card.title,
      place: card.region ? `${card.region.name}, ${card.destination.name}` : card.destination.name,
      capacity: card.capacity,
    }),
    // Dates in the URL only change the quote: canonical is the stay itself.
    path: stayPath(card.code),
    absoluteTitle: true,
    noindex: !stay.indexable,
  });
}

/** Hospedagem (docs/mockups/travel/05-stay, WhatsApp-request mode). */
export default async function StayPage(props: Props) {
  const loaded = await load(props);
  if (!loaded) notFound();
  const { stay, guests } = loaded;
  const t = await getTranslations('travel.crumbs');
  const card = stay.card;
  const path = stayPath(card.code);
  return (
    <>
      <TravelBreadcrumbs
        items={[
          { name: t('home'), path: '/' },
          { name: t('travel'), path: '/viajar' },
          { name: card.destination.name, path: destinationPath(card.destination) },
          { name: card.code, path },
        ]}
      />
      {stay.indexable ? <JsonLd data={stayJsonLd(stay, path)} /> : null}
      <StayScreen stay={stay} today={todayIso()} guests={guests} />
    </>
  );
}
