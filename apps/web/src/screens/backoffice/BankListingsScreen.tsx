'use client';

import {
  Badge,
  Button,
  Callout,
  DataTable,
  EmptyState,
  ErrorState,
  FunnelBars,
  LoadingState,
  Panel,
  Select,
  StatTile,
  StatusPill,
  formatBRL,
  formatDate,
  formatTime,
  type DataTableColumn,
} from '@casvitta/ui';
import { BackofficePageHeader } from '@casvitta/ui/backoffice';
import { useTranslations } from 'next-intl';
import { useState } from 'react';

import { formatNumber } from '@/lib/format';
import {
  BANK_LISTINGS_PAGE,
  useBankListings,
  useBankListingsSummary,
  type BankListingFilters,
  type BankMatchLevel,
  type StaffBankListing,
  type StaffBankSummary,
} from '@/lib/data/staff';

import {
  detailsRead,
  formatIsoDay,
  formatIsoDayMonth,
  lastAppliedSnapshot,
  reportNumber,
  runFailure,
  runMinutes,
} from './bank-listings';
import { formatDayTime } from './format';

const ALL = 'all';
const MATCH_LEVELS = [
  'building',
  'neighborhood_street',
  'street_unique',
  'neighborhood',
  'unmatched',
] as const satisfies readonly BankMatchLevel[];
const CONFIDENCES = ['alta', 'media', 'baixa'] as const;
const MODALITIES = ['auction_sfi', 'open_bid', 'direct_online', 'online', 'other'] as const;

/**
 * BO23 · Imóveis de bancos (docs/mockups/backoffice/23-bank-listings*). Health of the daily Caixa
 * read, counts, match quality in the cities with price data, and the listings themselves. Reads
 * only: every staff role sees the same screen.
 */
export function BankListingsScreen() {
  const t = useTranslations('backoffice.bankListings');
  const tShell = useTranslations('backoffice.shell');
  const tStates = useTranslations('backoffice.states');
  const summary = useBankListingsSummary();

  return (
    <>
      <BackofficePageHeader
        date={t('breadcrumb', { group: tShell('groups.operation') })}
        title={t('title')}
        description={t('description')}
      />
      {summary.isPending ? (
        <LoadingState title={tStates('loading', { subject: t('subject') })} />
      ) : summary.isError ? (
        <ErrorState
          title={tStates('errorTitle', { subject: t('subject') })}
          stillWorks={tStates('errorStillWorks')}
          howToFix={tStates('errorHowToFix')}
          primaryAction={<Button onClick={() => summary.refetch()}>{tStates('retry')}</Button>}
        />
      ) : (
        <div className="flex flex-col gap-6">
          <HealthStrip summary={summary.data} />
          <PublicStatus enabled={summary.data.public_enabled} />
          <div className="grid gap-6 xl:grid-cols-2">
            <CountsPanel summary={summary.data} />
            <QualityPanel summary={summary.data} />
          </div>
          <ListingsTable states={summary.data.by_state.map((s) => s.key)} />
        </div>
      )}
    </>
  );
}

// ------------------------------------------------------------------ health

export function HealthStrip({ summary }: { summary: StaffBankSummary }) {
  const t = useTranslations('backoffice.bankListings.health');
  const run = summary.runs[0];
  if (!run) {
    return (
      <Callout>
        <p>
          <strong>{t('neverTitle')}</strong> {t('neverBody')}
        </p>
      </Callout>
    );
  }
  const snapshot = lastAppliedSnapshot(summary);
  const started = new Date(run.started_at);
  const when = { date: formatDate(started), time: formatTime(started) };
  const minutes = runMinutes(run);
  const failure = runFailure(run);
  const n = (value: number | undefined) => (value === undefined ? t('none') : formatNumber(value));
  const details = detailsRead(run);

  return (
    <section aria-label={t('label')} className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile
          label={t('lastRun')}
          value={t(`status.${run.status as 'succeeded' | 'failed' | 'running'}`)}
          caption={
            minutes === undefined ? t('runWhen', when) : t('runWhenDuration', { ...when, minutes })
          }
          attention={run.status === 'failed'}
        />
        <StatTile
          label={t('generatedOn')}
          value={snapshot?.generated_on ? formatIsoDay(snapshot.generated_on) : t('none')}
        />
        <StatTile label={t('rows')} value={n(snapshot?.rows)} />
        <StatTile
          label={t('newRemoved')}
          value={`${n(reportNumber(snapshot, 'listed'))} · ${n(reportNumber(snapshot, 'delisted'))}`}
          caption={t('sinceYesterday')}
        />
        <StatTile
          label={t('priceChanges')}
          value={n(reportNumber(snapshot, 'price_changed'))}
          caption={t('sinceYesterday')}
        />
        <StatTile label={t('detailsRead')} value={n(details)} caption={t('detailsReadCaption')} />
      </div>
      {failure ? (
        <Callout tone="risk">
          <p>
            <strong className="text-danger">{t('failedTitle')}</strong>
            {' · '}
            {t('failedWhen', when)}
            {' · '}
            {failure.kind === 'countJump'
              ? failure.before !== undefined && failure.after !== undefined
                ? t('reasons.countJump', {
                    before: formatNumber(failure.before),
                    after: formatNumber(failure.after),
                  })
                : t('reasons.countJumpNoNumbers')
              : failure.kind === 'emptyList'
                ? t('reasons.emptyList')
                : t(`reasons.${failure.kind}`, { detail: failure.detail })}{' '}
            {t('keepsValid')}
          </p>
        </Callout>
      ) : null}
    </section>
  );
}

export function PublicStatus({ enabled }: { enabled: boolean }) {
  const t = useTranslations('backoffice.bankListings.public');
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-panel px-4 py-3">
      <p className="type-body-s text-fg">
        {t('label')} <strong>{enabled ? t('on') : t('off')}</strong> ·{' '}
        {enabled ? t('onNote') : t('offNote')}
      </p>
      <StatusPill tone={enabled ? 'success' : 'neutral'}>
        {enabled ? t('onPill') : t('offPill')}
      </StatusPill>
    </div>
  );
}

// ------------------------------------------------------------------ counts and quality

function countOf(list: StaffBankSummary['by_modality'], key: string): number {
  return list.find((c) => c.key === key)?.count ?? 0;
}

function CountsPanel({ summary }: { summary: StaffBankSummary }) {
  const t = useTranslations('backoffice.bankListings');
  const modalities = MODALITIES.filter((m) => countOf(summary.by_modality, m) > 0);
  return (
    <Panel title={t('counts.title')} as="h2">
      <div className="grid gap-6 md:grid-cols-2">
        <div className="flex flex-col gap-5">
          <StatTile
            label={t('counts.active')}
            value={formatNumber(summary.active)}
            caption={t('counts.delisted', { count: formatNumber(summary.delisted) })}
          />
          <div className="flex flex-col gap-2">
            <h3 className="type-body-s font-semibold text-fg">{t('counts.byModality')}</h3>
            <FunnelBars
              label={t('counts.byModality')}
              items={modalities.map((m) => {
                const value = countOf(summary.by_modality, m);
                return { key: m, label: t(`modality.${m}`), value, display: formatNumber(value) };
              })}
            />
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="type-body-s font-semibold text-fg">{t('counts.byState')}</h3>
          <FunnelBars
            label={t('counts.byState')}
            items={summary.by_state.map((s) => ({
              key: s.key,
              label: s.key,
              value: s.count,
              display: formatNumber(s.count),
            }))}
          />
        </div>
      </div>
    </Panel>
  );
}

function QualityPanel({ summary }: { summary: StaffBankSummary }) {
  const t = useTranslations('backoffice.bankListings');
  const covered = MATCH_LEVELS.reduce((sum, m) => sum + countOf(summary.match_levels, m), 0);
  return (
    <Panel title={t('quality.title', { count: formatNumber(covered) })} as="h2">
      {covered === 0 ? (
        <p className="type-body-s text-fg-muted">{t('quality.empty')}</p>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <h3 className="type-body-s font-semibold text-fg">{t('quality.matchTitle')}</h3>
            <FunnelBars
              label={t('quality.matchTitle')}
              items={MATCH_LEVELS.map((m) => {
                const value = countOf(summary.match_levels, m);
                return { key: m, label: t(`matchLevel.${m}`), value, display: formatNumber(value) };
              })}
            />
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="type-body-s font-semibold text-fg">{t('quality.confidenceTitle')}</h3>
            <FunnelBars
              label={t('quality.confidenceTitle')}
              items={CONFIDENCES.map((c) => {
                const value = countOf(summary.confidence, c);
                return { key: c, label: t(`confidence.${c}`), value, display: formatNumber(value) };
              })}
            />
          </div>
        </div>
      )}
    </Panel>
  );
}

// ------------------------------------------------------------------ table

export function ListingsTable({ states }: { states: string[] }) {
  const t = useTranslations('backoffice.bankListings');
  const tStates = useTranslations('backoffice.states');
  const [filters, setFilters] = useState<BankListingFilters>({});
  const listings = useBankListings(filters);
  const change = (patch: Partial<BankListingFilters>) =>
    setFilters((f) => ({ ...f, ...patch, offset: 0 }));
  const stateOptions = [...new Set([...states, ...(filters.state ? [filters.state] : [])])];
  const offset = filters.offset ?? 0;

  return (
    <section className="flex flex-col gap-4" aria-label={t('table.caption')}>
      <div role="group" aria-label={t('filters.label')} className="flex flex-wrap items-end gap-3">
        <Select
          label={t('filters.state')}
          value={filters.state ?? ALL}
          onValueChange={(v) => change({ state: v === ALL ? undefined : v })}
          options={[
            { value: ALL, label: t('filters.stateAll') },
            ...stateOptions.map((s) => ({ value: s, label: s })),
          ]}
          className="w-32"
        />
        <Select
          label={t('filters.status')}
          value={filters.status ?? ALL}
          onValueChange={(v) =>
            change({ status: v === ALL ? undefined : (v as 'active' | 'delisted') })
          }
          options={[
            { value: ALL, label: t('filters.statusAll') },
            { value: 'active', label: t('filters.statusActive') },
            { value: 'delisted', label: t('filters.statusDelisted') },
          ]}
          className="w-40"
        />
        <Select
          label={t('filters.match')}
          value={filters.match_level ?? ALL}
          onValueChange={(v) =>
            change({ match_level: v === ALL ? undefined : (v as BankMatchLevel) })
          }
          options={[
            { value: ALL, label: t('filters.matchAll') },
            ...[...MATCH_LEVELS, 'not_covered' as const].map((m) => ({
              value: m,
              label: t(`matchLevel.${m}`),
            })),
          ]}
          className="w-52"
        />
      </div>
      {listings.isPending ? (
        <LoadingState title={tStates('loading', { subject: t('subjectTable') })} />
      ) : listings.isError ? (
        <ErrorState
          title={tStates('errorTitle', { subject: t('subjectTable') })}
          stillWorks={tStates('errorStillWorks')}
          howToFix={tStates('errorHowToFix')}
          primaryAction={<Button onClick={() => listings.refetch()}>{tStates('retry')}</Button>}
        />
      ) : (
        <>
          <ListingsGrid rows={listings.data.items} />
          {listings.data.total > 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="type-body-s text-fg-muted">
                {t('table.footer', {
                  shown: formatNumber(
                    Math.min(listings.data.total, offset + listings.data.items.length),
                  ),
                  total: formatNumber(listings.data.total),
                })}
              </p>
              <div className="flex gap-2">
                {offset > 0 ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() =>
                      setFilters((f) => ({
                        ...f,
                        offset: Math.max(0, offset - BANK_LISTINGS_PAGE),
                      }))
                    }
                  >
                    {t('table.previous')}
                  </Button>
                ) : null}
                {offset + BANK_LISTINGS_PAGE < listings.data.total ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() =>
                      setFilters((f) => ({ ...f, offset: offset + BANK_LISTINGS_PAGE }))
                    }
                  >
                    {t('table.next')}
                  </Button>
                ) : null}
              </div>
            </div>
          ) : null}
        </>
      )}
    </section>
  );
}

export function ListingsGrid({ rows }: { rows: StaffBankListing[] }) {
  const t = useTranslations('backoffice.bankListings');

  const estimate = (row: StaffBankListing) => {
    if (row.estimate_confidence === 'baixa') return t('table.estimateLow');
    if (row.estimate_confidence && row.estimate_center_cents !== null) {
      return t('table.estimateValue', {
        value: formatBRL(row.estimate_center_cents),
        confidence: t(`confidenceShort.${row.estimate_confidence}`),
      });
    }
    if (row.match_level === 'unmatched') return t('table.estimateUnmatched');
    if (row.match_level === 'not_covered') return t('table.estimateNotCovered');
    return t('table.estimateNone');
  };

  const columns: DataTableColumn<StaffBankListing>[] = [
    {
      key: 'id',
      header: t('table.id'),
      cell: (row) => (
        <span className="flex flex-col items-start gap-1">
          <span className="font-mono tabular">{row.external_id}</span>
          {row.is_demo ? <Badge variant="demo">{t('demo')}</Badge> : null}
        </span>
      ),
    },
    {
      key: 'modality',
      header: t('table.modalityType'),
      cell: (row) => (
        <span className="flex flex-col">
          <span>{t(`modality.${row.modality}`)}</span>
          <span className="type-caption">{t(`propertyType.${row.property_type}`)}</span>
        </span>
      ),
    },
    {
      key: 'place',
      header: t('table.place'),
      cell: (row) => (
        <span>
          {row.city_name} / {row.neighborhood_raw ?? t('table.noValue')}{' '}
          <span aria-hidden="true">→</span> {row.neighborhood?.name ?? t('table.noValue')}
        </span>
      ),
    },
    {
      key: 'price',
      header: t('table.price'),
      numeric: true,
      cell: (row) => formatBRL(row.list_price_cents),
    },
    {
      key: 'second',
      header: t('table.secondAuction'),
      numeric: true,
      cell: (row) =>
        row.min_price_2nd_cents === null ? t('table.noValue') : formatBRL(row.min_price_2nd_cents),
    },
    {
      key: 'estimate',
      header: t('table.estimate'),
      cell: (row) => (
        <span className="flex flex-col items-start gap-1">
          <span>{estimate(row)}</span>
          {row.area_suspect ? (
            <StatusPill tone="attention">{t('table.areaSuspect')}</StatusPill>
          ) : null}
        </span>
      ),
    },
    {
      key: 'detail',
      header: t('table.detailRead'),
      cell: (row) => (
        <span className="font-mono tabular whitespace-nowrap">
          {row.detail_fetched_at ? formatDayTime(row.detail_fetched_at) : t('table.detailNotRead')}
        </span>
      ),
    },
    {
      key: 'seen',
      header: t('table.seen'),
      cell: (row) => (
        <span className="font-mono tabular whitespace-nowrap">
          {row.status === 'delisted'
            ? t('table.removedOn', { date: formatIsoDayMonth(row.last_seen_on) })
            : formatIsoDayMonth(row.last_seen_on)}
        </span>
      ),
    },
  ];

  return (
    <DataTable
      caption={t('table.caption')}
      columns={columns}
      rows={rows}
      rowKey={(row) => row.id}
      empty={<EmptyState title={t('table.empty')} />}
    />
  );
}
