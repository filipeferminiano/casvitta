'use client';

import { TripSearch, type TripSearchShortcut, type TripSearchValue } from '@casvitta/ui';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';

import { track } from '@/lib/analytics';
import { daysBetween } from '@/lib/travel-dates';
import { travelResultsHref } from '@/lib/travel-search-params';

export type TravelDestinationOption = { state: string; slug: string; name: string };

type Location = 'travel_home' | 'destination' | 'results';

/**
 * TripSearch wired to the app: copy from the catalog, the `search` event (counts only, never the
 * dates) and the results URL. An unknown destination is tracked as `free_text` and shown as an
 * error under the field.
 */
export function TravelSearch({
  destinations,
  today,
  location,
  shortcuts,
  defaultValue,
  footer,
  className,
}: {
  destinations: TravelDestinationOption[];
  today: string;
  location: Location;
  shortcuts?: TripSearchShortcut[];
  defaultValue?: { query?: string; checkin?: string; checkout?: string; guests?: number };
  footer?: ReactNode;
  className?: string;
}) {
  const t = useTranslations('travel.search');
  const router = useRouter();
  const options = destinations.map((d) => ({
    value: `${d.state.toLowerCase()}/${d.slug}`,
    label: `${d.name}, ${d.state}`,
  }));

  const onSubmit = ({ query, match, checkin, checkout, guests, filters }: TripSearchValue) => {
    const hasDates = Boolean(checkin && checkout);
    track({
      name: 'search',
      transaction: 'stay',
      search_term: match ? match.value.split('/')[1]! : 'free_text',
      travel_tab: 'stay',
      has_dates: hasDates,
      days_ahead: hasDates ? daysBetween(today, checkin) : 0,
      nights: hasDates ? daysBetween(checkin, checkout) : 0,
      guests,
      location,
    });
    if (!match) {
      return query.trim()
        ? t('destinationUnknown', { query: query.trim() })
        : t('destinationRequired');
    }
    const [state, slug] = match.value.split('/') as [string, string];
    router.push(travelResultsHref({ state, slug }, { checkin, checkout, guests, filters }));
    return undefined;
  };

  return (
    <TripSearch
      labels={{
        destination: t('destination'),
        destinationPlaceholder: t('destinationPlaceholder'),
        checkin: t('checkin'),
        checkout: t('checkout'),
        guests: t('guests'),
        guestsOption: (count) => t('guestsOption', { count }),
        submit: t('submit'),
        shortcuts: t('shortcuts'),
        dateMissing: t('dateMissing'),
        dateOrder: t('dateOrder'),
        datePast: t('datePast'),
      }}
      options={options}
      today={today}
      shortcuts={shortcuts}
      defaultValue={defaultValue}
      onSubmit={onSubmit}
      footer={footer}
      className={className}
    />
  );
}
