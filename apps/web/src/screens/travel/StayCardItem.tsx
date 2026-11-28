import { Badge, SourceBadge, StayCard } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { DemoBadge } from '@/components/badges';
import { stayPath, type StayCardData } from '@/lib/data/travel';

import { cardPrice, dayMonth, money } from './travel-format';

export type StayListName = 'results' | 'destination' | 'peak_dates' | 'travel_home';

/** A stay card with the catalog's copy, the CRECI for brokers and `select_item` on click. */
export async function StayCardItem({
  card,
  list,
  index,
  query = '',
  pkg,
  showAvailability = false,
}: {
  card: StayCardData;
  list: StayListName;
  index: number;
  /** Dates and guests carried to the stay page (?entrada=…). */
  query?: string;
  pkg?: { cents: number | null | undefined; nights: number | null | undefined };
  showAvailability?: boolean;
}) {
  const t = await getTranslations('travel.common');
  const price = cardPrice(card, pkg);
  const place = card.region
    ? t('place', { region: card.region.name, destination: card.destination.name })
    : card.destination.name;
  const state = card.availability;
  return (
    <StayCard
      href={`${stayPath(card.code)}${query}`}
      title={card.title}
      place={place}
      specs={t('specs', { bedrooms: card.bedrooms, capacity: card.capacity })}
      photoLabel={t('photo')}
      source={
        <SourceBadge kind={card.host.source_kind}>
          {t(`source.${card.host.source_kind}`)}
        </SourceBadge>
      }
      badges={
        card.sponsored || card.is_demo ? (
          <>
            {card.sponsored ? <Badge variant="sponsored">{t('sponsored')}</Badge> : null}
            {card.is_demo ? <DemoBadge /> : null}
          </>
        ) : null
      }
      price={
        price.kind === 'none'
          ? '—'
          : price.kind === 'nightly'
            ? money(price.cents)
            : money(price.cents)
      }
      priceUnit={
        price.kind === 'total'
          ? t('totalFor', { nights: price.nights })
          : price.kind === 'package'
            ? t('package', { nights: price.nights })
            : t('perNight')
      }
      host={
        <span className="flex flex-wrap items-center gap-1.5">
          {card.host.display_name}
          {card.host.creci ? <Badge variant="creci">{card.host.creci}</Badge> : null}
        </span>
      }
      footer={
        showAvailability && state && state !== 'unavailable' ? (
          <span data-availability={state} className="font-semibold">
            {state === 'free_from' && card.free_from
              ? t('availability.free_from', { date: dayMonth(card.free_from) })
              : t(`availability.${state}`)}
          </span>
        ) : (
          <span className="text-fg-muted">{t('whatsappMode')}</span>
        )
      }
      renderLink={(href, props, children) => (
        <Link href={href} {...props}>
          {children}
        </Link>
      )}
      linkProps={{
        'data-track': 'select_item',
        'data-track-item-id': card.code,
        'data-track-item-list-name': list,
        'data-track-index': String(index),
        'data-track-source-kind': card.host.source_kind,
        'data-track-sponsored': String(card.sponsored),
      }}
    />
  );
}
