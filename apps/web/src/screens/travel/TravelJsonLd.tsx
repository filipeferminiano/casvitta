/**
 * schema.org for Casvitta Viagens: BreadcrumbList on every page; VacationRental (or
 * LodgingBusiness for pousadas and hotels) on indexable stay pages. No AggregateRating: reviews
 * only come from paid stays, which this milestone does not have.
 */
import { SITE_URL } from '@/config/site';
import type { StayDetail } from '@/lib/data/travel';
import { JsonLd } from '@/screens/market/MarketJsonLd';

type Crumb = { name: string; path: string };

export function TravelBreadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <JsonLd
      data={{
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        itemListElement: items.map((item, index) => ({
          '@type': 'ListItem',
          position: index + 1,
          name: item.name,
          item: `${SITE_URL}${item.path}`,
        })),
      }}
    />
  );
}

/** "14h" → "14:00", "9h30" → "09:30" (schema.org wants HH:MM). */
export function isoTime(hours: string): string {
  const match = /^(\d{1,2})h(\d{2})?$/.exec(hours);
  return match ? `${match[1]!.padStart(2, '0')}:${match[2] ?? '00'}` : hours;
}

export function stayJsonLd(stay: StayDetail, path: string): Record<string, unknown> {
  const card = stay.card;
  const inn = card.host.kind === 'inn_hotel';
  return {
    '@context': 'https://schema.org',
    '@type': inn ? 'LodgingBusiness' : 'VacationRental',
    identifier: card.code,
    name: card.title,
    url: `${SITE_URL}${path}`,
    description: stay.description,
    // The region only: the exact address is never public.
    address: {
      '@type': 'PostalAddress',
      addressLocality: card.destination.name,
      addressRegion: card.destination.state,
      addressCountry: 'BR',
    },
    checkinTime: isoTime(stay.checkin_time),
    checkoutTime: isoTime(stay.checkout_time),
    petsAllowed: stay.max_pets > 0,
    ...(inn
      ? {}
      : {
          containsPlace: {
            '@type': 'Accommodation',
            additionalType: card.kind,
            numberOfBedrooms: card.bedrooms,
            numberOfBathroomsTotal: stay.bathrooms,
            occupancy: { '@type': 'QuantitativeValue', value: card.capacity },
            amenityFeature: card.amenities.map((a) => ({
              '@type': 'LocationFeatureSpecification',
              name: a,
              value: true,
            })),
          },
        }),
  };
}
