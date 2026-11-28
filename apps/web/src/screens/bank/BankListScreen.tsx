import {
  Breadcrumbs,
  Button,
  Callout,
  cn,
  EmptyState,
  filterChipClass,
  Skeleton,
  SourceNote,
} from '@casvitta/ui';
import { Bell, SearchX } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';

import { TrackOnMount } from '@/components/TrackOnMount';
import {
  bankCityPath,
  bankFilterKeys,
  hasNarrowingFilters,
  MODALITY_PARAM,
  withBankFilters,
  type BankFilters,
} from '@/lib/bank-search-params';
import { formatIsoDate } from '@/lib/bank-format';
import { BANK_PAGE_SIZE, type BankListingPage } from '@/lib/data/bank-listings';
import { formatUpdated, formatWindowMonth } from '@/lib/market-format';
import { AuctionForm } from '@/screens/marketplace/AuctionForm';

import {
  BankFilterBar,
  BankSortSelect,
  type CityOption,
  type NeighborhoodOption,
} from './BankFilterBar';
import { BankListingCard } from './BankListingCard';
import { NotSellerNote, RiskList } from './BankParts';

const MODALITIES = Object.keys(MODALITY_PARAM) as NonNullable<BankFilters['modality']>[];

/**
 * P1 · /leilao (mockups 62 desktop, 63 mobile, 64 states): Imóveis da CAIXA e leilões. Header
 * with filters, then `results` (streamed: BankResults), and the side column with "Antes de dar
 * um lance" and the WhatsApp alert. No map view and no photos (we have neither coordinates nor
 * the right to show the bank's photos).
 */
export function BankListScreen({
  filters,
  cityName,
  cities,
  neighborhoods,
  alertRegions,
  results,
}: {
  filters: BankFilters;
  cityName: string;
  cities: CityOption[];
  neighborhoods: NeighborhoodOption[];
  alertRegions: string;
  results: ReactNode;
}) {
  const t = useTranslations('bankListings');
  const tCrumbs = useTranslations('bankListings.crumbs');
  const toggles = [
    { key: 'financing', label: t('list.filters.financing'), on: filters.financing },
    { key: 'fgts', label: t('list.filters.fgts'), on: filters.fgts },
    { key: 'belowRange', label: t('list.filters.belowRange'), on: filters.belowRange },
  ] as const;

  return (
    <div className="flex flex-col">
      <section className="border-b border-line bg-canvas">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 pt-4 pb-5 md:px-8 md:pt-6 xl:px-20">
          <Breadcrumbs
            label={tCrumbs('label')}
            renderLink={(href, children) => <Link href={href}>{children}</Link>}
            items={[
              { label: tCrumbs('home'), href: '/' },
              { label: tCrumbs('buy'), href: '/comprar' },
              { label: tCrumbs('list') },
            ]}
          />
          <h1 className="max-w-[24ch] type-display-l text-[28px] leading-9 md:text-[40px] md:leading-[46px]">
            {t('list.title', { city: cityName })}
          </h1>
          <p className="max-w-[65ch] type-body text-fg-strong">{t('list.lead')}</p>
          <NotSellerNote />
          <BankFilterBar filters={filters} cities={cities} neighborhoods={neighborhoods} />
          <nav aria-label={t('list.filters.label')} className="flex flex-wrap gap-2">
            {toggles.map((toggle) => (
              <Link
                key={toggle.key}
                href={withBankFilters(filters, { [toggle.key]: !toggle.on })}
                aria-pressed={toggle.on}
                className={filterChipClass(toggle.on)}
              >
                {toggle.label}
              </Link>
            ))}
          </nav>
        </div>
      </section>

      <div className="mx-auto grid w-full max-w-7xl gap-6 px-4 pt-5 pb-14 md:px-8 lg:grid-cols-[minmax(0,1fr)_340px] xl:px-20">
        <div className="flex min-w-0 flex-col gap-4">{results}</div>
        <aside className="flex flex-col gap-4">
          <RiskList />
          <div id="avise-me" className="scroll-mt-20">
            <AuctionForm
              stacked
              title={t('alert.title')}
              description={t('alert.description')}
              consentLabel={t('alert.consent')}
              submitLabel={t('alert.submit')}
              initialRegions={alertRegions}
            />
          </div>
        </aside>
      </div>
    </div>
  );
}

/** The results column for one page of listings (all states of mockup 64). */
export function BankResultsView({
  filters,
  cityName,
  page,
  unknownNeighborhood = false,
}: {
  filters: BankFilters;
  cityName: string;
  page: BankListingPage;
  unknownNeighborhood?: boolean;
}) {
  const t = useTranslations('bankListings.list');
  const tModality = useTranslations('bankListings.modality');
  const tEstimate = useTranslations('bankListings.estimate');
  const counts = new Map(page.modality_counts.map((c) => [c.key, c.count]));
  const all = page.modality_counts.reduce((sum, c) => sum + c.count, 0);
  const pages = Math.max(1, Math.ceil(page.total / BANK_PAGE_SIZE));
  const narrowed = hasNarrowingFilters(filters);
  const alertAction = (
    <Button asChild variant={narrowed ? 'secondary' : 'primary'}>
      <a href="#avise-me">
        <Bell aria-hidden="true" strokeWidth={1.6} />
        {t('createAlert')}
      </a>
    </Button>
  );
  const windowEnd =
    page.items.find((i) => i.estimate)?.estimate?.window_end ?? page.market_source?.window_end;

  const trackKey = withBankFilters(filters, {});

  return (
    <>
      <TrackOnMount
        key={trackKey}
        event={{
          name: 'view_bank_listings',
          search_term: filters.city,
          neighborhood: filters.neighborhood ?? '',
          modality: filters.modality ?? 'all',
          results_count: page.total,
          filters: bankFilterKeys(filters),
          estimates_available: page.estimates_available,
          is_demo: page.items.some((i) => i.is_demo),
        }}
      />
      {unknownNeighborhood ? (
        <Callout tone="attention">{t('unknownNeighborhood', { city: cityName })}</Callout>
      ) : null}

      {all > 0 ? (
        <nav aria-label={t('filters.modalityChips')} className="flex flex-wrap gap-2">
          {[null, ...MODALITIES].map((m) => {
            const active = filters.modality === m;
            const count = m ? (counts.get(m) ?? 0) : all;
            if (m && !count && !active) return null;
            return (
              <Link
                key={m ?? 'all'}
                href={withBankFilters(filters, { modality: m })}
                aria-current={active ? 'true' : undefined}
                className={cn(
                  filterChipClass(false),
                  active && 'border-fg bg-fg text-white hover:bg-ink-700',
                )}
              >
                {m ? tModality(m) : t('filters.all')}
                <span
                  className={cn(
                    'font-mono text-[12px] tabular',
                    active ? 'text-white' : 'text-fg-muted',
                  )}
                >
                  {count.toLocaleString('pt-BR')}
                </span>
              </Link>
            );
          })}
        </nav>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="type-body-s text-fg-strong" aria-live="polite">
          {t.rich('count', {
            count: page.total,
            city: cityName,
            strong: (c) => <strong className="text-fg">{c}</strong>,
          })}
          {page.list_generated_on
            ? ` · ${t('listDate', { date: formatIsoDate(page.list_generated_on) })}`
            : null}
        </p>
        {page.total > 1 ? <BankSortSelect filters={filters} /> : null}
      </div>

      {page.total > 0 ? (
        page.estimates_available ? (
          <div className="flex flex-col gap-1 rounded-control border border-line bg-panel p-3 type-caption text-fg-strong">
            <p>
              <strong className="text-fg">{t('howToRead.title')}</strong> {t('howToRead.body')}
            </p>
            <SourceNote
              source={tEstimate('source')}
              updated={
                page.market_source?.refreshed_at
                  ? tEstimate('updated', { date: formatUpdated(page.market_source.refreshed_at) })
                  : undefined
              }
              items={
                windowEnd ? [t('howToRead.window', { month: formatWindowMonth(windowEnd) })] : []
              }
            />
          </div>
        ) : (
          <Callout tone="info" title={`${cityName}:`}>
            <p>{t('noEstimatesCity')}</p>
          </Callout>
        )
      ) : null}

      {page.total === 0 ? (
        narrowed ? (
          <EmptyState
            icon={<SearchX strokeWidth={1.6} />}
            title={t('zero.title')}
            description={filters.financing ? t('zero.financing') : t('zero.generic')}
            actions={
              <>
                <Button asChild>
                  <Link href={bankCityPath(filters.state, filters.city)}>{t('zero.clear')}</Link>
                </Button>
                {alertAction}
              </>
            }
          />
        ) : (
          <EmptyState
            icon={<SearchX strokeWidth={1.6} />}
            title={t('emptyCity.title', { city: cityName })}
            description={t('emptyCity.description')}
            actions={alertAction}
          />
        )
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {page.items.map((item) => (
            <li key={`${item.source}/${item.external_id}`}>
              <BankListingCard listing={item} hideNotCovered={!page.estimates_available} />
            </li>
          ))}
        </ul>
      )}

      {pages > 1 ? (
        <nav
          aria-label={t('pagination.label')}
          className="flex items-center justify-between gap-3 border-t border-line pt-4"
        >
          {filters.page > 1 ? (
            <Button asChild variant="secondary">
              <Link href={withBankFilters(filters, { page: filters.page - 1 })}>
                {t('pagination.previous')}
              </Link>
            </Button>
          ) : (
            <span />
          )}
          <span className="type-body-s text-fg-muted">
            {t('pagination.page', { page: filters.page, pages })}
          </span>
          {filters.page < pages ? (
            <Button asChild variant="secondary">
              <Link href={withBankFilters(filters, { page: filters.page + 1 })}>
                {t('pagination.next')}
              </Link>
            </Button>
          ) : (
            <span />
          )}
        </nav>
      ) : null}
    </>
  );
}

/** Loading state (mockup 64): the shape of the cards, and what is happening. */
export function BankResultsLoading() {
  const t = useTranslations('bankListings.list');
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-4">
      <p className="type-body-s text-fg-muted">{t('loading')}</p>
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <li key={i} className="flex flex-col gap-3 rounded-card border border-line bg-panel p-4">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-5 w-3/4" />
            <Skeleton className="h-7 w-1/3" />
            <Skeleton className="h-3 w-full" />
          </li>
        ))}
      </ul>
    </div>
  );
}
