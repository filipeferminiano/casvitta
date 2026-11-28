import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { cityLabel, formatFullPrice, placeLabel } from '@/lib/bank-format';
import { bankNow, getBankListing } from '@/lib/data/bank-listings';
import { publicMetadata } from '@/lib/metadata';
import { BankDetailScreen } from '@/screens/bank/BankDetailScreen';

export const revalidate = 3600;

type Props = { params: Promise<{ id: string }> };

const VALID_ID = /^[0-9A-Za-z-]{4,40}$/;

async function load(id: string) {
  return VALID_ID.test(id) ? getBankListing('caixa', id) : null;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const listing = await load(id);
  if (!listing) return {};
  const t = await getTranslations('bankListings');
  const place = placeLabel(listing);
  const values = {
    type: t(`type.${listing.property_type}`),
    place: place ?? '',
    city: cityLabel(listing.city_name, listing.city_slug),
  };
  return publicMetadata({
    title: t(place ? 'meta.detailTitle' : 'meta.detailTitleNoPlace', values),
    description: t('meta.detailDescription', {
      modality: t(`modality.${listing.modality}`),
      price: formatFullPrice(listing.list_price_cents),
    }),
    path: `/leilao/caixa/${listing.external_id}`,
    // Demo records and listings gone from the bank's list are not indexed.
    noindex: listing.is_demo || listing.status === 'delisted',
  });
}

/** P2 · mockups 65, 66, 67. 404 while the feature is off (BANK_LISTINGS_PUBLIC / live flag). */
export default async function Page({ params }: Props) {
  const { id } = await params;
  const listing = await load(id);
  if (!listing) notFound();
  return <BankDetailScreen listing={listing} now={bankNow()} />;
}
