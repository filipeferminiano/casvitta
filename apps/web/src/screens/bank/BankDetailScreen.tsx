import { Breadcrumbs, Button, Callout, cn } from '@casvitta/ui';
import { Bell, Diamond, ExternalLink, FileText } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';

import { DemoBadge } from '@/components/badges';
import {
  cityLabel,
  formatArea,
  formatEventAt,
  formatFullPrice,
  formatIsoDate,
  placeLabel,
  prettyAddress,
} from '@/lib/bank-format';
import { TrackOnMount } from '@/components/TrackOnMount';
import { bankCityPath, bankItemId } from '@/lib/bank-search-params';
import type { BankListingDetail, BankSaleEvent } from '@/lib/data/bank-listings';

import { DetailEstimate } from './BankEstimate';
import { auctionStep } from './BankListingCard';
import {
  ModalityChip,
  NoPhotoBlock,
  NotSellerNote,
  RiskList,
  SaleByCaixaChip,
  useYesNo,
} from './BankParts';

/**
 * P2 · /leilao/caixa/{id} (mockups 65 desktop, 66 mobile, 67 states). The bank sells; the only
 * actions link to the bank (and the WhatsApp alert). A listing removed from the bank's list stays
 * readable with the actions disabled.
 */
export function BankDetailScreen({ listing, now }: { listing: BankListingDetail; now: Date }) {
  const t = useTranslations('bankListings');
  const tCrumbs = useTranslations('bankListings.crumbs');
  const city = cityLabel(listing.city_name, listing.city_slug);
  const place = placeLabel(listing);
  const removed = listing.status === 'delisted';
  const area = formatArea(listing.area_private_m2);
  const specs = [
    area ? t('specs.privateArea', { area }) : formatArea(listing.area_total_m2 ?? listing.area_m2),
    listing.property_type === 'land' || !listing.area_private_m2
      ? listing.area_land_m2
        ? t('specs.landArea', { area: formatArea(listing.area_land_m2) ?? '' })
        : null
      : null,
    listing.bedrooms ? t('specs.bedrooms', { n: listing.bedrooms }) : null,
    listing.parking ? t('specs.parking', { n: listing.parking }) : null,
  ].filter(Boolean);
  const title = [t(`type.${listing.property_type}`), place, city].filter(Boolean).join(' · ');
  const price = listing.compared_price_cents ?? listing.list_price_cents;

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 pt-4 pb-14 md:px-8 md:pt-8 xl:px-20">
      <TrackOnMount
        event={{
          name: 'view_bank_listing',
          item_id: bankItemId(listing),
          item_category: listing.property_type,
          modality: listing.modality,
          neighborhood: listing.neighborhood?.slug ?? '',
          has_estimate: listing.estimate !== null,
          price_vs_estimate: listing.price_vs_estimate ?? listing.no_estimate_reason ?? 'none',
          listing_status: listing.status,
          is_demo: listing.is_demo,
          value: price / 100,
          currency: 'BRL',
        }}
      />
      <Breadcrumbs
        label={tCrumbs('label')}
        renderLink={(href, children) => <Link href={href}>{children}</Link>}
        items={[
          { label: tCrumbs('home'), href: '/' },
          { label: tCrumbs('list'), href: '/leilao' },
          { label: city, href: bankCityPath(listing.state, listing.city_slug) },
          ...(listing.neighborhood
            ? [
                {
                  label: listing.neighborhood.name,
                  href: bankCityPath(listing.state, listing.city_slug, listing.neighborhood.slug),
                },
              ]
            : []),
          { label: listing.external_id },
        ]}
      />

      {removed && listing.delisted_on ? (
        <Callout
          tone="attention"
          title={t('detail.removed.title', { date: formatIsoDate(listing.delisted_on) })}
        >
          <p>{t('detail.removed.body')}</p>
        </Callout>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:gap-x-8">
        <header className="flex flex-col gap-3 lg:col-start-1 lg:row-start-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <ModalityChip modality={listing.modality} />
            <SaleByCaixaChip />
            {listing.is_demo ? <DemoBadge /> : null}
          </div>
          <h1 className="type-display-l text-[28px] leading-9 md:text-[32px] md:leading-[38px]">
            {title}
          </h1>
          <p className="type-body-s text-fg-strong">
            {[prettyAddress(listing.address), ...specs].join(' · ')}
          </p>
          <p className="font-mono type-caption">
            {t('detail.caixaNumber', { id: listing.external_id })}
          </p>
          <NoPhotoBlock type={listing.property_type} size="page" />
        </header>

        <aside className="flex flex-col gap-3 lg:sticky lg:top-20 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start">
          <PricePanel listing={listing} now={now} />
          <Actions listing={listing} disabled={removed} />
          <NotSellerNote />
        </aside>

        <div className="flex flex-col gap-5 lg:col-start-1 lg:row-start-2">
          <DetailEstimate
            listing={listing}
            source={listing.market_source}
            citySlug={listing.city_slug}
          />
          <Conditions listing={listing} />
          <History listing={listing} />
          <RiskList />
        </div>
      </div>
    </div>
  );
}

function PricePanel({ listing, now }: { listing: BankListingDetail; now: Date }) {
  const t = useTranslations('bankListings');
  const appraisal = (
    <p className="type-caption">
      {t('detail.appraisal')}{' '}
      <span className="font-mono tabular">{formatFullPrice(listing.appraisal_cents)}</span>
    </p>
  );
  const big = 'font-mono text-[24px] leading-8 font-semibold tabular';

  let body: ReactNode;
  if (listing.modality === 'auction_sfi') {
    body = <AuctionSteps listing={listing} now={now} />;
  } else if (listing.modality === 'open_bid') {
    const event = listing.events[0] ?? listing.next_event;
    const at = event ? formatEventAt(event.starts_at) : null;
    body = (
      <div className="flex flex-col gap-1">
        <p className="type-caption">{t('detail.minBid')}</p>
        <p className={big}>{formatFullPrice(listing.list_price_cents)}</p>
        <p className="type-body-s text-fg-strong">
          {at ? t('detail.bidAt', { date: at.date, time: at.time }) : t('detail.bidDateSoon')}
        </p>
      </div>
    );
  } else {
    body = (
      <div className="flex flex-col gap-1">
        <p className="type-caption">{t('detail.price')}</p>
        <p className={big}>{formatFullPrice(listing.list_price_cents)}</p>
        <p className="type-body-s text-fg-strong">
          {listing.modality === 'direct_online' ? t('detail.anytime') : t('detail.atCaixa')}
        </p>
      </div>
    );
  }
  return (
    <section
      aria-label={t(`modality.${listing.modality}`)}
      className="flex flex-col gap-3 rounded-card border border-line bg-panel p-4"
      data-testid="bank-price"
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <ModalityChip modality={listing.modality} />
        <SaleByCaixaChip />
      </div>
      {body}
      {appraisal}
    </section>
  );
}

type StepState = 'next' | 'later' | 'past' | null;

function AuctionSteps({ listing, now }: { listing: BankListingDetail; now: Date }) {
  const t = useTranslations('bankListings.detail');
  const find = (step: 'first' | 'second'): BankSaleEvent | undefined =>
    listing.events.find((e) => auctionStep(e.label) === step);
  const first = find('first');
  const second = find('second');
  const upcoming = [first, second]
    .filter((e): e is BankSaleEvent => Boolean(e) && new Date(e!.starts_at) >= now)
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  const stateOf = (event: BankSaleEvent | undefined): StepState => {
    if (!event) return null;
    if (new Date(event.starts_at) < now) return 'past';
    return upcoming[0] === event ? 'next' : 'later';
  };
  const firstAt = first ? formatEventAt(first.starts_at) : null;

  return (
    <div className="flex flex-col gap-2">
      <Step
        title={t('first')}
        state={stateOf(first)}
        when={firstAt ? `${firstAt.date} ${firstAt.time}` : t('dateSoon')}
        price={formatFullPrice(listing.min_price_1st_cents ?? listing.list_price_cents)}
      />
      <Step
        title={t('second')}
        state={stateOf(second)}
        when={
          second
            ? `${formatEventAt(second.starts_at).date} ${formatEventAt(second.starts_at).time}`
            : t('dateSoon')
        }
        price={
          listing.min_price_2nd_cents != null ? formatFullPrice(listing.min_price_2nd_cents) : null
        }
        soon={
          listing.min_price_2nd_cents == null ? (
            <>
              <span className="type-body font-semibold text-fg-muted">{t('secondSoon')}</span>
              <span className="type-caption">{t('secondSoonHint')}</span>
            </>
          ) : null
        }
      />
      {firstAt ? (
        <p className="type-caption text-fg-strong">{t('afterFirst', { date: firstAt.dayMonth })}</p>
      ) : null}
    </div>
  );
}

function Step({
  title,
  state,
  when,
  price,
  soon,
}: {
  title: string;
  state: StepState;
  when: string;
  price: string | null;
  soon?: ReactNode;
}) {
  const t = useTranslations('bankListings.detail');
  return (
    <div
      className={cn(
        'flex flex-col gap-1 rounded-control border p-3',
        state === 'next' ? 'border-2 border-action bg-action-subtle' : 'border-line',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="type-body-s font-semibold">{title}</p>
        {state ? (
          <span
            className={cn(
              'inline-flex items-center gap-1 rounded-pill px-2 py-0.5 type-caption font-semibold',
              state === 'next' ? 'text-action-hover' : 'bg-subtle text-fg-strong',
            )}
          >
            {state === 'next' ? (
              <Diamond aria-hidden="true" strokeWidth={0} className="size-3 fill-current" />
            ) : null}
            {t(state)}
          </span>
        ) : null}
      </div>
      <p className="font-mono type-caption text-fg-strong">{when}</p>
      {price ? (
        <p className="font-mono text-[22px] leading-8 font-semibold tabular">{price}</p>
      ) : (
        soon
      )}
    </div>
  );
}

function Actions({ listing, disabled }: { listing: BankListingDetail; disabled: boolean }) {
  const t = useTranslations('bankListings');
  const alertHref = `${bankCityPath(listing.state, listing.city_slug, listing.neighborhood?.slug)}#avise-me`;
  if (disabled) {
    return (
      <div className="flex flex-col gap-2" aria-label={t('detail.actions.label')} role="group">
        <Button disabled className="w-full">
          <ExternalLink aria-hidden="true" strokeWidth={1.6} />
          {t('detail.actions.view')}
        </Button>
        {listing.edital_url ? (
          <Button disabled variant="secondary" className="w-full">
            {t('detail.actions.edital')}
          </Button>
        ) : null}
        <Button disabled variant="secondary" className="w-full">
          {t('detail.actions.alert')}
        </Button>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2" aria-label={t('detail.actions.label')} role="group">
      <Button asChild className="w-full">
        <a
          href={listing.detail_url}
          target="_blank"
          rel="noopener noreferrer"
          data-track="bank_outbound_click"
          data-track-target="caixa_page"
          data-track-item-id={bankItemId(listing)}
          data-track-modality={listing.modality}
        >
          {t('detail.actions.view')}
          <ExternalLink aria-hidden="true" strokeWidth={1.6} />
          <span className="sr-only">{t('newTab')}</span>
        </a>
      </Button>
      {listing.edital_url ? (
        <Button asChild variant="secondary" className="w-full">
          <a
            href={listing.edital_url}
            target="_blank"
            rel="noopener noreferrer"
            data-track="bank_outbound_click"
            data-track-target="edital"
            data-track-item-id={bankItemId(listing)}
            data-track-modality={listing.modality}
          >
            <FileText aria-hidden="true" strokeWidth={1.6} />
            {t('detail.actions.edital')}
            <span className="sr-only">{t('newTab')}</span>
          </a>
        </Button>
      ) : null}
      <Button asChild variant="secondary" className="w-full">
        <Link
          href={alertHref}
          data-track="bank_alert_click"
          data-track-location="detail"
          data-track-item-id={bankItemId(listing)}
        >
          <Bell aria-hidden="true" strokeWidth={1.6} />
          {t('detail.actions.alert')}
        </Link>
      </Button>
    </div>
  );
}

function Conditions({ listing }: { listing: BankListingDetail }) {
  const t = useTranslations('bankListings.detail.conditions');
  const tUnknown = useTranslations('bankListings.yesNo');
  const yesNo = useYesNo();
  const rows: { key: string; label: string; value: string }[] = [
    { key: 'financing', label: t('financing'), value: yesNo(listing.financing_accepted) },
    { key: 'fgts', label: t('fgts'), value: yesNo(listing.accepts_fgts) },
    { key: 'cash', label: t('cashOnly'), value: yesNo(listing.cash_only) },
    { key: 'condo', label: t('condo'), value: listing.condo_debt_rule ?? tUnknown('unknown') },
    { key: 'tax', label: t('tax'), value: listing.tax_debt_rule ?? tUnknown('unknown') },
    // The bank never publishes occupancy: always "Não informado".
    { key: 'occupancy', label: t('occupancy'), value: t('occupancyValue') },
  ];
  return (
    <section
      aria-labelledby="condicoes"
      className="flex flex-col gap-2 rounded-card border border-line bg-panel p-5"
    >
      <h2 id="condicoes" className="type-title">
        {t('title')}
      </h2>
      <dl className="flex flex-col">
        {rows.map((row) => (
          <div
            key={row.key}
            data-testid={`condition-${row.key}`}
            className="flex flex-col gap-1 border-b border-line py-2.5 last:border-b-0 sm:flex-row sm:justify-between sm:gap-6"
          >
            <dt className="shrink-0 type-body-s text-fg-strong">{row.label}</dt>
            <dd className="type-body-s font-semibold sm:max-w-[65%] sm:text-right">{row.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function History({ listing }: { listing: BankListingDetail }) {
  const t = useTranslations('bankListings.detail.history');
  const tModality = useTranslations('bankListings.modality');
  const modality = (v: unknown) =>
    typeof v === 'string' &&
    ['direct_online', 'online', 'open_bid', 'auction_sfi', 'other'].includes(v)
      ? tModality(v as BankListingDetail['modality'])
      : '—';
  const money = (v: unknown) => (typeof v === 'number' ? formatFullPrice(v) : '—');
  const rows = listing.history.map((item, i) => {
    const date = formatIsoDate(item.on);
    switch (item.kind) {
      case 'price_changed':
        return {
          key: `${i}`,
          label: t('price'),
          value: t('change', { before: money(item.before), after: money(item.after), date }),
        };
      case 'modality_changed':
        return {
          key: `${i}`,
          label: t('modality'),
          value: t('change', { before: modality(item.before), after: modality(item.after), date }),
        };
      case 'delisted':
        return { key: `${i}`, label: t('delisted'), value: date };
      case 'relisted':
        return { key: `${i}`, label: t('relisted'), value: date };
      default:
        return { key: `${i}`, label: t('listed'), value: date };
    }
  });
  if (!listing.history.some((h) => h.kind === 'price_changed')) {
    rows.push({
      key: 'unchanged',
      label: t('price'),
      value: t('unchanged', { date: formatIsoDate(listing.last_seen_on) }),
    });
  }
  return (
    <section
      aria-labelledby="historico"
      className="flex flex-col gap-2 rounded-card border border-line bg-panel p-5"
    >
      <h2 id="historico" className="type-title">
        {t('title')}
      </h2>
      <dl className="flex flex-col">
        {rows.map((row) => (
          <div
            key={row.key}
            className="flex flex-col gap-1 border-b border-line py-2.5 last:border-b-0 sm:flex-row sm:justify-between sm:gap-6"
          >
            <dt className="type-body-s text-fg-strong">{row.label}</dt>
            <dd className="font-mono type-body-s font-semibold tabular sm:text-right">
              {row.value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
