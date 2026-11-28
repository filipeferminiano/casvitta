import { PriceRangeBar, SourceNote } from '@casvitta/ui';
import { ArrowRight } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';

import { formatCardPrice, parseAreaBand } from '@/lib/bank-format';
import type { BankListingCard, BankMarketSource } from '@/lib/data/bank-listings';
import { formatUpdated, formatWindowMonth } from '@/lib/market-format';

/**
 * "Quanto pagaram por aqui": the bank's price against the ITBI estimate (mockups 62, 65, 67).
 * Always a range, the number of sales, "Estimativa · não é laudo", "Não é recomendação", the
 * period and the source. Never "oportunidade" or a sale badge: the comparison is a fact with its
 * sample size.
 */

type Listing = Pick<
  BankListingCard,
  | 'modality'
  | 'property_type'
  | 'estimate'
  | 'compared_price_cents'
  | 'price_vs_estimate'
  | 'no_estimate_reason'
  | 'neighborhood'
>;

/** Card version: one line of verdict, the compact bar and the sales count; or the reason. */
export function CardEstimate({
  listing,
  hideNotCovered = false,
}: {
  listing: Listing;
  /** The list already explains once that the city has no price data. */
  hideNotCovered?: boolean;
}) {
  const t = useTranslations('bankListings');
  const { estimate, compared_price_cents: price, price_vs_estimate: verdict } = listing;
  if (estimate && price != null && verdict) {
    const low = formatCardPrice(estimate.low_cents);
    const high = formatCardPrice(estimate.high_cents);
    return (
      <div className="flex flex-col gap-1 border-t border-line pt-3">
        <p className="type-caption font-semibold text-fg">{t(`comparison.${verdict}`)}</p>
        <PriceRangeBar
          low={estimate.low_cents}
          high={estimate.high_cents}
          price={price}
          markerLabel={t('card.marker')}
          label={t('card.barLabel', {
            marker: t('card.marker'),
            price: formatCardPrice(price),
            low,
            high,
          })}
        />
        <p className="font-mono text-[11px] leading-4 tabular text-fg-muted">
          {t('card.paid', {
            low,
            high,
            n: estimate.comparables,
            confidence: t(`confidence.${estimate.confidence}`),
          })}
        </p>
      </div>
    );
  }
  const reason = listing.no_estimate_reason;
  if (!reason || (hideNotCovered && reason === 'not_covered')) return null;
  return (
    <p className="rounded-control bg-subtle px-3 py-2 type-caption text-fg-strong">
      {t('noEstimate.prefix')} {t(`noEstimate.${reason}`)}
    </p>
  );
}

/** Detail version (mockups 65, 67): bar, three facts, disclaimers, source, neighborhood link. */
export function DetailEstimate({
  listing,
  source,
  citySlug,
}: {
  listing: Listing;
  source: BankMarketSource | null;
  citySlug: string;
}) {
  const t = useTranslations('bankListings');
  const { estimate, compared_price_cents: price, price_vs_estimate: verdict } = listing;
  const sfi = listing.modality === 'auction_sfi';
  const hood = listing.neighborhood;
  const hoodLink = hood ? (
    <Link
      href={`/preco-m2/${citySlug}/${hood.slug}`}
      className="inline-flex min-h-11 items-center gap-1 self-start type-body-s font-semibold text-action underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
    >
      {t('estimate.neighborhoodLink', { name: hood.name })}
      <ArrowRight aria-hidden="true" strokeWidth={1.6} className="size-4" />
    </Link>
  ) : null;

  return (
    <section
      aria-labelledby="quanto-pagaram"
      className="flex flex-col gap-4 rounded-card border border-line bg-panel p-5"
      data-testid="bank-estimate"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="quanto-pagaram" className="type-title">
          {t('estimate.title')}
        </h2>
        <span className="rounded-chip bg-subtle px-1.5 py-0.5 text-[12px] leading-4 font-medium text-fg-muted">
          {t('estimate.badge')}
        </span>
      </div>
      {estimate && price != null && verdict ? (
        <>
          <p className="type-body-s font-semibold">{t(`comparison.${verdict}`)}</p>
          <PriceRangeBar
            size="large"
            low={estimate.low_cents}
            high={estimate.high_cents}
            price={price}
            markerLabel={t(sfi ? 'estimate.markerSecond' : 'estimate.markerCaixa', {
              price: formatCardPrice(price),
            })}
            label={t('card.barLabel', {
              marker: t(sfi ? 'estimate.markerSecond' : 'estimate.markerCaixa', { price: '' }),
              price: formatCardPrice(price),
              low: formatCardPrice(estimate.low_cents),
              high: formatCardPrice(estimate.high_cents),
            })}
          />
          <dl className="grid gap-3 sm:grid-cols-3">
            <Fact
              label={t('estimate.paidLabel')}
              value={
                <>
                  <span className="whitespace-nowrap">{formatCardPrice(estimate.low_cents)} –</span>{' '}
                  <span className="whitespace-nowrap">{formatCardPrice(estimate.high_cents)}</span>
                </>
              }
              caption={<BandCaption band={estimate.area_band} type={listing.property_type} />}
            />
            <Fact
              label={t('estimate.salesLabel')}
              value={t('estimate.salesValue', { n: estimate.comparables })}
              caption={t('estimate.salesCaption')}
            />
            <Fact
              label={t('estimate.confidenceLabel')}
              value={t(`confidence.${estimate.confidence}`)}
              caption={t('estimate.window', { month: formatWindowMonth(estimate.window_end) })}
            />
          </dl>
          <p className="type-caption text-fg-strong">
            {t(sfi ? 'estimate.notAdviceSfi' : 'estimate.notAdvice')}
          </p>
          <SourceNote
            source={t('estimate.source')}
            updated={
              source?.refreshed_at
                ? t('estimate.updated', { date: formatUpdated(source.refreshed_at) })
                : undefined
            }
          />
          {hoodLink}
        </>
      ) : (
        <>
          <p className="rounded-control bg-subtle px-3 py-2 type-body-s text-fg-strong">
            {t('noEstimate.prefix')} {t(`noEstimate.${listing.no_estimate_reason ?? 'few_sales'}`)}
          </p>
          {hoodLink ? (
            <>
              <p className="type-body-s text-fg-muted">{t('noEstimate.hint')}</p>
              {hoodLink}
            </>
          ) : null}
        </>
      )}
    </section>
  );
}

function Fact({
  label,
  value,
  caption,
}: {
  label: ReactNode;
  value: ReactNode;
  caption: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 rounded-control border border-line p-3">
      <dt className="type-caption">{label}</dt>
      <dd className="flex flex-col gap-1">
        <span className="font-mono text-[20px] leading-7 font-semibold tabular">{value}</span>
        <span className="type-caption">{caption}</span>
      </dd>
    </div>
  );
}

function BandCaption({
  band,
  type,
}: {
  band: string | null;
  type: BankListingCard['property_type'];
}) {
  const t = useTranslations('bankListings');
  const parsed = parseAreaBand(band);
  const typeLabel = t(`typePlural.${type}`);
  if (!parsed) return <>{t('estimate.band.none', { type: typeLabel })}</>;
  return (
    <>{t(`estimate.band.${parsed.key}`, { type: typeLabel, min: parsed.min, max: parsed.max })}</>
  );
}
