import { cardLinkClass, cn } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';

import { DemoBadge } from '@/components/badges';
import {
  cityLabel,
  formatArea,
  formatCardPrice,
  formatEventAt,
  placeLabel,
  prettyAddress,
} from '@/lib/bank-format';
import { bankDetailPath, bankItemId } from '@/lib/bank-search-params';
import type { BankListingCard as Card } from '@/lib/data/bank-listings';

import { CardEstimate } from './BankEstimate';
import { ModalityChip, NoPhotoBlock, SaleByCaixaChip, useYesNo } from './BankParts';

/** "1º Leilão" / "2º Leilão" from the bank's event labels. */
export function auctionStep(label: string): 'first' | 'second' | null {
  if (/2/.test(label)) return 'second';
  if (/1/.test(label)) return 'first';
  return null;
}

/** Specs line: "64 m² · 2 quartos · 1 vaga" (land: the land area). */
export function useSpecs() {
  const t = useTranslations('bankListings.specs');
  return (
    listing: Pick<Card, 'area_m2' | 'area_land_m2' | 'bedrooms' | 'parking' | 'property_type'>,
  ) =>
    [
      formatArea(listing.property_type === 'land' ? listing.area_land_m2 : listing.area_m2) ??
        formatArea(listing.area_land_m2),
      listing.bedrooms ? t('bedrooms', { n: listing.bedrooms }) : null,
      listing.parking ? t('parking', { n: listing.parking }) : null,
    ]
      .filter(Boolean)
      .join(' · ');
}

/**
 * Bank listing card without photo (mockups 62, 64, 68, 69): type and modality chips, place,
 * address, specs, the bank's price per modality, appraisal, financing and the estimate bar or the
 * reason it is missing. No broker line, no CRECI. Leilão SFI shows both auction prices
 * (decision: mockup 64 variant A); the 2nd is "Em breve" until the bank's page is read.
 */
export function BankListingCard({
  listing,
  hideNotCovered = false,
  trackLocation = 'list',
  className,
}: {
  listing: Card;
  hideNotCovered?: boolean;
  /** Where the card is shown, for `select_bank_listing`. */
  trackLocation?: 'list' | 'neighborhood_module';
  className?: string;
}) {
  const t = useTranslations('bankListings');
  const yesNo = useYesNo();
  const specs = useSpecs()(listing);
  const place = placeLabel(listing);
  const city = cityLabel(listing.city_name, listing.city_slug);
  const next = listing.next_event ? formatEventAt(listing.next_event.starts_at) : null;

  return (
    <article
      className={cn(
        'relative flex h-full flex-col overflow-hidden rounded-card border border-line bg-panel has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-focus',
        className,
      )}
      data-testid="bank-card"
    >
      <NoPhotoBlock type={listing.property_type} />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          <ModalityChip modality={listing.modality} />
          <SaleByCaixaChip />
          {listing.is_demo ? <DemoBadge /> : null}
        </div>
        <p className="type-caption">
          {[t(`type.${listing.property_type}`), [place, city].filter(Boolean).join(', ')].join(
            ' · ',
          )}
        </p>
        <h3 className="type-body font-semibold text-fg">
          <Link
            href={bankDetailPath(listing.source, listing.external_id)}
            className={cardLinkClass}
            data-track="select_bank_listing"
            data-track-item-id={bankItemId(listing)}
            data-track-modality={listing.modality}
            data-track-location={trackLocation}
          >
            {prettyAddress(listing.address)}
          </Link>
        </h3>
        {specs ? <p className="type-body-s text-fg-strong">{specs}</p> : null}

        <div className="flex flex-col gap-0.5 pt-1">
          {listing.modality === 'auction_sfi' ? (
            <>
              <p className="flex items-baseline gap-2">
                <span className="font-mono type-caption">{t('card.first')}</span>
                <span className="font-mono text-[18px] leading-6 font-semibold tabular">
                  {formatCardPrice(listing.min_price_1st_cents ?? listing.list_price_cents)}
                </span>
              </p>
              <p className="flex items-baseline gap-2">
                <span className="font-mono type-caption">{t('card.second')}</span>
                {listing.min_price_2nd_cents != null ? (
                  <span className="font-mono text-[18px] leading-6 font-semibold tabular">
                    {formatCardPrice(listing.min_price_2nd_cents)}
                  </span>
                ) : (
                  <span className="type-body-s font-semibold text-fg-muted">{t('card.soon')}</span>
                )}
              </p>
              {next && listing.next_event ? (
                <p className="font-mono type-caption text-fg-strong">
                  {t('card.stepOn', {
                    step: t(
                      auctionStep(listing.next_event.label) === 'second'
                        ? 'card.second'
                        : 'card.first',
                    ),
                    date: next.date,
                    time: next.time,
                  })}
                </p>
              ) : null}
            </>
          ) : (
            <>
              <span className="font-mono type-caption">
                {listing.modality === 'open_bid' ? t('card.minBid') : t('card.price')}
              </span>
              <span className="font-mono text-[22px] leading-7 font-semibold tabular">
                {formatCardPrice(listing.list_price_cents)}
              </span>
              {listing.modality === 'open_bid' ? (
                next ? (
                  <span className="font-mono type-caption text-fg-strong">
                    {t('card.bidOn', { date: next.date, time: next.time })}
                  </span>
                ) : null
              ) : (
                <span className="font-mono type-caption text-fg-strong">
                  {listing.modality === 'direct_online' ? t('card.anytime') : t('card.atCaixa')}
                </span>
              )}
            </>
          )}
          <p className="type-caption">
            {t('card.appraisal')}{' '}
            <span className="font-mono tabular">{formatCardPrice(listing.appraisal_cents)}</span>
          </p>
          <p className="type-caption">
            {t('card.financing')} {yesNo(listing.financing_accepted)}
          </p>
        </div>
        <div className="mt-auto">
          <CardEstimate listing={listing} hideNotCovered={hideNotCovered} />
        </div>
      </div>
    </article>
  );
}
