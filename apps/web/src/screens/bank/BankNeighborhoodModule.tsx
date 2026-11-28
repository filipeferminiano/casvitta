import { SourceNote } from '@casvitta/ui';
import { ArrowRight } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';

import { bankCityPath } from '@/lib/bank-search-params';
import type { BankListingPage } from '@/lib/data/bank-listings';
import { formatUpdated, formatWindowMonth } from '@/lib/market-format';

import { BankListingCard } from './BankListingCard';
import { NotSellerNote } from './BankParts';

/**
 * P3 · "Imóveis da CAIXA em {bairro}" on the neighborhood price page (mockup 68): up to three
 * cards and "Ver todos". Not rendered without listings or while the feature is off.
 */
export function BankNeighborhoodModule({
  page,
  name,
  state,
  city,
  neighborhood,
}: {
  page: BankListingPage | null;
  name: string;
  state: string;
  city: string;
  neighborhood: string;
}) {
  const t = useTranslations('bankListings');
  if (!page || page.total === 0 || page.items.length === 0) return null;
  const windowEnd = page.items.find((i) => i.estimate)?.estimate?.window_end;
  return (
    <section aria-labelledby="imoveis-caixa" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div className="flex flex-col gap-1">
          <h2 id="imoveis-caixa" className="type-title">
            {t('neighborhood.title', { name })}
          </h2>
          <p className="type-body-s text-fg-strong">{t('neighborhood.lead')}</p>
        </div>
        <Link
          href={bankCityPath(state, city, neighborhood)}
          data-track="open_bank_listings"
          data-track-location="neighborhood_module"
          className="inline-flex min-h-11 items-center gap-1 type-body-s font-semibold text-action underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
        >
          {t('neighborhood.all', { count: page.total })}
          <ArrowRight aria-hidden="true" strokeWidth={1.6} className="size-4" />
        </Link>
      </div>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {page.items.slice(0, 3).map((item) => (
          <li key={`${item.source}/${item.external_id}`}>
            <BankListingCard listing={item} trackLocation="neighborhood_module" />
          </li>
        ))}
      </ul>
      <p className="type-caption">{t('neighborhood.note')}</p>
      <SourceNote
        source={t('estimate.source')}
        updated={
          page.market_source?.refreshed_at
            ? t('estimate.updated', { date: formatUpdated(page.market_source.refreshed_at) })
            : undefined
        }
        items={
          windowEnd ? [t('list.howToRead.window', { month: formatWindowMonth(windowEnd) })] : []
        }
      />
      <NotSellerNote />
    </section>
  );
}
