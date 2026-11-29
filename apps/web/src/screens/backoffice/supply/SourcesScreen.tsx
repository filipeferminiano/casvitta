'use client';

import {
  Button,
  Callout,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Panel,
  Select,
  StatusPill,
  filterChipClass,
  type DataTableColumn,
} from '@casvitta/ui';
import { BackofficePageHeader, Dialog, Textarea } from '@casvitta/ui/backoffice';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';

import { can, useStaffMe } from '@/lib/data/staff';
import {
  SOURCES_PAGE,
  usePlatformRanking,
  useSupplyBudget,
  useSupplyRuns,
  useSupplySource,
  useSupplySources,
  useSwitchSource,
  type PlatformRank,
  type SourceFilters,
  type SupplyBudget,
  type SupplyRun,
  type SupplySource,
  type SupplySourcePage,
} from '@/lib/data/supply';
import { formatNumber, formatPercent } from '@/lib/format';
import { StaffApiError } from '@/lib/staff-api';

import { formatDayTime } from '../format';

const STATUS_KEYS = ['all', 'ok', 'robots', 'blocked', 'failing', 'off'] as const;
const ROBOTS_TONE = {
  unknown: 'neutral',
  allowed: 'success',
  disallowed: 'neutral',
  blocked: 'danger',
} as const;
const HEALTH_TONE = {
  unknown: 'neutral',
  ok: 'success',
  degraded: 'attention',
  failing: 'danger',
} as const;
const PORTALS = ['ZAP', 'Viva Real', 'OLX', 'QuintoAndar', 'Imovelweb'];
const ALL = 'all';
/** Prospect 360 on the admin host (BO18). */
const prospectHref = (id: string) => `/prospeccao/${id}`;

/**
 * BO35 · Fontes e execuções (docs/mockups/backoffice/35-sources-runs, 32-35-states). Every agency
 * website we probed or crawl: its agency, platform, robots.txt, structured data, sitemaps, the
 * stock seen on portals (internal count) and health; crawl runs and the daily budget. Kill
 * switches are Admin only, with a reason that goes to the audit log.
 */
export function SourcesScreen() {
  const t = useTranslations('backoffice.supplySources');
  const tShell = useTranslations('backoffice.shell');
  const me = useStaffMe().data;
  const [filters, setFilters] = useState<SourceFilters>({ q: '', offset: 0 });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [switching, setSwitching] = useState<SupplySource | null>(null);
  const sources = useSupplySources(filters);
  const runs = useSupplyRuns();
  const budget = useSupplyBudget();
  const ranking = usePlatformRanking();
  const admin = can(me, 'supply.admin');

  return (
    <>
      <BackofficePageHeader
        date={t('breadcrumb', { group: tShell('groups.supply') })}
        title={t('title')}
        description={t('description')}
      />
      <div className="flex flex-col gap-6">
        {runs.data ? <DegradedCallout runs={runs.data} /> : null}
        <section className="flex flex-col gap-3">
          <h2 className="type-title">{t('sourcesTitle')}</h2>
          {sources.isPending ? (
            <LoadingState title={t('loading')} />
          ) : sources.isError ? (
            <ErrorState
              title={t('errorTitle')}
              stillWorks={t('errorBody')}
              primaryAction={<Button onClick={() => sources.refetch()}>{t('retry')}</Button>}
            />
          ) : (
            <>
              <SourceFiltersBar page={sources.data} filters={filters} onChange={setFilters} />
              {sources.data.items.length ? (
                <SourcesTable
                  page={sources.data}
                  admin={admin}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                  onSwitch={setSwitching}
                />
              ) : (
                <EmptyState title={t('runs.emptyTitle')} description={t('runs.emptyBody')} />
              )}
              <Pager page={sources.data} filters={filters} onChange={setFilters} />
            </>
          )}
          {selectedId ? (
            <SourceDetailPanel id={selectedId} onClose={() => setSelectedId(null)} />
          ) : null}
        </section>
        <div className="grid items-start gap-5 xl:grid-cols-3">
          {budget.data ? <BudgetPanel budget={budget.data} /> : null}
          <PlatformsPanel rows={ranking.data ?? []} />
          <PortalsPanel />
        </div>
        <section className="flex flex-col gap-3">
          <h2 className="type-title">{t('runs.title')}</h2>
          {runs.data && runs.data.length ? (
            <RunsTable runs={runs.data} />
          ) : runs.isPending ? null : (
            <EmptyState title={t('runs.emptyTitle')} description={t('runs.emptyBody')} />
          )}
        </section>
      </div>
      {switching ? <SwitchDialog source={switching} onClose={() => setSwitching(null)} /> : null}
    </>
  );
}

// ------------------------------------------------------------------ sources

export function SourceFiltersBar({
  page,
  filters,
  onChange,
}: {
  page: SupplySourcePage;
  filters: SourceFilters;
  onChange: (filters: SourceFilters) => void;
}) {
  const t = useTranslations('backoffice.supplySources');
  const [q, setQ] = useState(filters.q);
  const current = filters.status ?? ALL;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <form
          className="w-72"
          onSubmit={(e) => {
            e.preventDefault();
            onChange({ ...filters, q: q.trim(), offset: 0 });
          }}
        >
          <Input
            label={t('search')}
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </form>
        <div className="w-64">
          <Select
            label={t('platformFilter')}
            value={filters.platform ?? ALL}
            onValueChange={(value) =>
              onChange({ ...filters, platform: value === ALL ? undefined : value, offset: 0 })
            }
            options={[
              { value: ALL, label: t('platformAll') },
              ...page.platforms.map((p) => ({
                value: p.platform,
                label: `${p.platform === '(nenhuma)' ? t('platformNone') : p.platform} (${formatNumber(p.sources)})`,
              })),
            ]}
          />
        </div>
      </div>
      <div role="group" aria-label={t('statusLabel')} className="flex flex-wrap gap-2">
        {STATUS_KEYS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={current === key}
            className={filterChipClass(current === key)}
            onClick={() =>
              onChange({ ...filters, status: key === ALL ? undefined : key, offset: 0 })
            }
          >
            {t(`status.${key}`, { count: formatNumber(page.statuses[key] ?? 0) })}
          </button>
        ))}
      </div>
    </div>
  );
}

export function SourcesTable({
  page,
  admin,
  selectedId,
  onSelect,
  onSwitch,
}: {
  page: SupplySourcePage;
  admin: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onSwitch: (source: SupplySource) => void;
}) {
  const t = useTranslations('backoffice.supplySources');
  const columns: DataTableColumn<SupplySource>[] = [
    {
      key: 'domain',
      header: t('table.domain'),
      cell: (row) => (
        <div className="flex flex-col items-start">
          <button
            type="button"
            aria-pressed={row.id === selectedId}
            aria-label={t('table.openDetail', { domain: row.domain })}
            onClick={() => onSelect(row.id)}
            className="min-h-11 rounded-control text-left font-semibold text-fg-strong underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-focus"
          >
            {row.domain}
          </button>
          <a
            href={`https://${row.domain}/`}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={t('table.openSite', { domain: row.domain })}
            className="type-body-s text-action underline-offset-4 hover:underline"
          >
            {t('table.siteLink')}
          </a>
        </div>
      ),
    },
    {
      key: 'agency',
      header: t('table.agency'),
      cell: (row) =>
        row.agency_prospect_id ? (
          <Link
            href={prospectHref(row.agency_prospect_id)}
            className="text-fg-strong underline-offset-4 hover:underline"
          >
            {row.agency_name ?? row.agency_prospect_id}
          </Link>
        ) : (
          <span className="text-fg-muted">{t('table.noAgency')}</span>
        ),
    },
    { key: 'platform', header: t('table.platform'), cell: (row) => row.platform ?? '—' },
    {
      key: 'robots',
      header: t('table.robots'),
      cell: (row) => (
        <StatusPill tone={ROBOTS_TONE[row.robots_status]}>
          {t(`robots.${row.robots_status}`)}
        </StatusPill>
      ),
    },
    {
      key: 'structured',
      header: t('table.structured'),
      cell: (row) => (row.has_json_ld ? t('table.yes') : '—'),
    },
    {
      key: 'sitemaps',
      header: t('table.sitemaps'),
      numeric: true,
      cell: (row) => formatNumber(row.sitemaps),
    },
    {
      key: 'portal',
      header: t('table.portal'),
      numeric: true,
      cell: (row) => formatNumber(row.portal_listings),
    },
    {
      key: 'collected',
      header: t('table.collected'),
      numeric: true,
      cell: (row) => formatNumber(row.indexed_listings),
    },
    {
      key: 'probe',
      header: t('table.lastProbe'),
      cell: (row) => (row.last_probe_at ? formatDayTime(row.last_probe_at) : '—'),
    },
    {
      key: 'health',
      header: t('table.health'),
      cell: (row) => (
        <StatusPill tone={HEALTH_TONE[row.health]}>{t(`health.${row.health}`)}</StatusPill>
      ),
    },
    {
      key: 'switch',
      header: t('table.switch'),
      cell: (row) =>
        admin ? (
          <Button size="sm" variant="secondary" onClick={() => onSwitch(row)}>
            {row.enabled ? t('table.turnOff') : t('table.turnOn')}
          </Button>
        ) : row.enabled ? (
          t('table.yes')
        ) : (
          <span className="type-body-s text-fg-muted">
            {t('table.offReason', { reason: row.disabled_reason ?? '—' })}
          </span>
        ),
    },
  ];
  return (
    <DataTable
      caption={t('table.caption')}
      columns={columns}
      rows={page.items}
      rowKey={(r) => r.id}
    />
  );
}

function Pager({
  page,
  filters,
  onChange,
}: {
  page: SupplySourcePage;
  filters: SourceFilters;
  onChange: (filters: SourceFilters) => void;
}) {
  const t = useTranslations('backoffice.supplySources.table');
  if (page.total <= SOURCES_PAGE) return null;
  const from = filters.offset + 1;
  const to = Math.min(filters.offset + SOURCES_PAGE, page.total);
  return (
    <div className="flex items-center gap-3 type-body-s">
      <span>
        {t('page', {
          from: formatNumber(from),
          to: formatNumber(to),
          total: formatNumber(page.total),
        })}
      </span>
      <Button
        size="sm"
        variant="secondary"
        disabled={filters.offset === 0}
        onClick={() => onChange({ ...filters, offset: Math.max(0, filters.offset - SOURCES_PAGE) })}
      >
        {t('previous')}
      </Button>
      <Button
        size="sm"
        variant="secondary"
        disabled={to >= page.total}
        onClick={() => onChange({ ...filters, offset: filters.offset + SOURCES_PAGE })}
      >
        {t('next')}
      </Button>
    </div>
  );
}

export function SourceDetailPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useTranslations('backoffice.supplySources');
  const detail = useSupplySource(id);
  const data = detail.data;
  if (!data) {
    return detail.isPending ? <LoadingState title={t('loading')} /> : null;
  }
  const signals = data.signals as {
    generator?: string | null;
    asset_hosts?: Record<string, number>;
    json_ld_types?: string[];
  };
  const hosts = Object.entries(signals.asset_hosts ?? {});
  return (
    <Panel
      as="h2"
      title={t('detail.title', { domain: data.domain })}
      aside={
        <Button size="sm" variant="ghost" onClick={onClose}>
          {t('switchDialog.close')}
        </Button>
      }
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill tone={ROBOTS_TONE[data.robots_status]}>
              {t(`robots.${data.robots_status}`)}
            </StatusPill>
            <StatusPill tone={HEALTH_TONE[data.health]}>{t(`health.${data.health}`)}</StatusPill>
            {data.agency_prospect_id ? (
              <Link
                href={prospectHref(data.agency_prospect_id)}
                className="type-body-s text-action underline-offset-4 hover:underline"
              >
                {t('detail.agencyLink')} · {data.agency_name}
              </Link>
            ) : null}
          </div>
          <section className="flex flex-col gap-2">
            <h3 className="type-title">{t('detail.signalsTitle')}</h3>
            <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-2 type-body-s">
              <dt className="text-fg-muted">{t('table.platform')}</dt>
              <dd className="font-semibold">{data.platform ?? '—'}</dd>
              <dt className="text-fg-muted">{t('detail.generator')}</dt>
              <dd>{signals.generator ?? '—'}</dd>
              <dt className="text-fg-muted">{t('detail.assetHosts')}</dt>
              <dd className="font-mono text-[13px]">
                {hosts.length
                  ? hosts.map(([host, n]) => `${host} (${n})`).join(' · ')
                  : t('detail.none')}
              </dd>
              <dt className="text-fg-muted">{t('detail.jsonLd')}</dt>
              <dd>
                {signals.json_ld_types?.length
                  ? signals.json_ld_types.join(', ')
                  : t('detail.none')}
              </dd>
            </dl>
          </section>
          <section className="flex flex-col gap-2">
            <h3 className="type-title">
              {t('detail.sitemapsTitle', { count: data.sitemap_urls.length })}
            </h3>
            {data.sitemap_urls.length ? (
              <ul className="flex flex-col gap-1 font-mono text-[13px] break-all">
                {data.sitemap_urls.map((url) => (
                  <li key={url}>{url}</li>
                ))}
              </ul>
            ) : (
              <p className="type-body-s text-fg-muted">{t('detail.noSitemaps')}</p>
            )}
          </section>
        </div>
        <section className="flex flex-col gap-2">
          <h3 className="type-title">{t('detail.portalTitle')}</h3>
          {data.portal_streets.length ? (
            <ul className="flex flex-col divide-y divide-line border-t border-line type-body-s">
              {data.portal_streets.map((s) => (
                <li
                  key={`${s.street_name}-${s.neighborhood_name}`}
                  className="flex justify-between py-2"
                >
                  <span>
                    {s.street_name} <span className="text-fg-muted">· {s.neighborhood_name}</span>
                  </span>
                  <span className="font-mono tabular">{formatNumber(s.listings)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="type-body-s text-fg-muted">{t('detail.noPortal')}</p>
          )}
          <p className="type-body-s text-fg-muted">{t('detail.collectedNote')}</p>
        </section>
      </div>
    </Panel>
  );
}

function SwitchDialog({ source, onClose }: { source: SupplySource; onClose: () => void }) {
  const t = useTranslations('backoffice.supplySources');
  const switcher = useSwitchSource();
  const [reason, setReason] = useState('');
  const turningOff = source.enabled;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await switcher.mutateAsync({ id: source.id, enabled: !turningOff, reason: reason.trim() });
      onClose();
    } catch {
      // Shown below.
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={
        turningOff
          ? t('switchDialog.offTitle', { domain: source.domain })
          : t('switchDialog.onTitle', { domain: source.domain })
      }
      description={turningOff ? t('switchDialog.offDescription') : undefined}
      closeLabel={t('switchDialog.close')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Textarea
          label={t('switchDialog.reason')}
          help={t('switchDialog.reasonHelp')}
          required
          minLength={3}
          maxLength={300}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        {switcher.error ? (
          <p className="type-body-s text-danger">
            {switcher.error instanceof StaffApiError ? switcher.error.message : t('errorBody')}
          </p>
        ) : null}
        <div className="flex gap-2">
          <Button type="submit" loading={switcher.isPending}>
            {turningOff ? t('table.turnOff') : t('table.turnOn')}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('switchDialog.cancel')}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------ panels

export function BudgetPanel({ budget }: { budget: SupplyBudget }) {
  const t = useTranslations('backoffice.supplySources.budget');
  const ratio = budget.daily_cap ? Math.min(1, budget.pages_today / budget.daily_cap) : 0;
  return (
    <Panel title={t('title')} as="h2">
      <p className="font-mono type-title tabular">
        {t('used', { used: formatNumber(budget.pages_today), cap: formatNumber(budget.daily_cap) })}
      </p>
      <div
        role="progressbar"
        aria-label={t('label')}
        aria-valuemin={0}
        aria-valuemax={budget.daily_cap}
        aria-valuenow={budget.pages_today}
        className="mt-3 h-2 rounded-pill bg-subtle"
      >
        <div className="h-2 rounded-pill bg-fg-strong" style={{ width: `${ratio * 100}%` }} />
      </div>
      <dl className="mt-4 flex flex-col divide-y divide-line type-body-s">
        <div className="flex justify-between py-2">
          <dt>{t('reserved', { share: formatPercent(budget.recheck_share, 0) })}</dt>
          <dd className="font-mono tabular">
            {t('pages', { count: formatNumber(budget.recheck_reserved) })}
          </dd>
        </div>
        <div className="flex justify-between py-2">
          <dt>{t('perHost')}</dt>
          <dd className="font-mono tabular">
            {t('pages', { count: formatNumber(budget.per_host_cap) })}
          </dd>
        </div>
      </dl>
    </Panel>
  );
}

export function PlatformsPanel({ rows }: { rows: PlatformRank[] }) {
  const t = useTranslations('backoffice.supplySources.platforms');
  return (
    <Panel title={t('title')} as="h2">
      {rows.length ? (
        <table className="w-full border-collapse type-body-s">
          <thead>
            <tr className="border-b border-line text-left text-fg-muted">
              <th scope="col" className="py-2 font-medium">
                {t('platform')}
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                {t('agencies')}
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                {t('share')}
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                {t('cumulative')}
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                {t('parser')}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 12).map((r) => (
              <tr key={r.platform} className="border-b border-line">
                <th scope="row" className="py-2 text-left font-normal break-all">
                  {r.platform}
                </th>
                <td className="py-2 text-right font-mono tabular">{formatNumber(r.agencies)}</td>
                <td className="py-2 text-right font-mono tabular">{formatPercent(r.share, 1)}</td>
                <td className="py-2 text-right font-mono tabular">
                  {formatPercent(r.cumulative, 1)}
                </td>
                <td className="py-2 text-right">{r.build_parser ? t('build') : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="type-body-s text-fg-muted">{t('empty')}</p>
      )}
      <p className="mt-3 type-body-s text-fg-muted">{t('basis')}</p>
    </Panel>
  );
}

function PortalsPanel() {
  const t = useTranslations('backoffice.supplySources.portals');
  return (
    <Panel title={t('title')} as="h2">
      <ul className="flex flex-col divide-y divide-line type-body-s">
        {PORTALS.map((name) => (
          <li key={name} className="flex justify-between py-2">
            <span>{name}</span>
            <span className="text-fg-muted">{t('noParser')}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 type-body-s text-fg-muted">{t('note')}</p>
    </Panel>
  );
}

// ------------------------------------------------------------------ runs

function runSource(run: SupplyRun, t: ReturnType<typeof useTranslations>): string {
  if (run.source === 'agency_site_probe') {
    const sites = run.scope.sites;
    return t('probe', { count: formatNumber(typeof sites === 'number' ? sites : run.rows_read) });
  }
  return run.source;
}

export function RunsTable({ runs }: { runs: SupplyRun[] }) {
  const t = useTranslations('backoffice.supplySources.runs');
  const statusPill = (run: SupplyRun) =>
    run.status === 'ok' ? (
      <StatusPill tone="success">{t('statusOk')}</StatusPill>
    ) : run.status === 'degraded' ? (
      <StatusPill tone="attention">{t('statusDegraded')}</StatusPill>
    ) : run.status === 'failed' ? (
      <StatusPill tone="danger" title={run.error ?? undefined}>
        {t('statusFailed')}
      </StatusPill>
    ) : (
      <StatusPill tone="info">{t('statusRunning')}</StatusPill>
    );
  const columns: DataTableColumn<SupplyRun>[] = [
    { key: 'source', header: t('source'), cell: (run) => runSource(run, t) },
    {
      key: 'when',
      header: t('when'),
      cell: (run) =>
        `${formatDayTime(run.started_at)}${run.finished_at ? ` · ${formatDayTime(run.finished_at).split(' ')[1]}` : ''}`,
    },
    { key: 'operator', header: t('operator'), cell: (run) => run.operator },
    {
      key: 'pages',
      header: t('pages'),
      numeric: true,
      cell: (run) => (run.pages_fetched === null ? '—' : formatNumber(run.pages_fetched)),
    },
    {
      key: 'robots',
      header: t('robots'),
      numeric: true,
      cell: (run) =>
        run.pages_skipped_robots === null ? '—' : formatNumber(run.pages_skipped_robots),
    },
    {
      key: 'stopped',
      header: t('stopped'),
      cell: (run) =>
        run.stopped_reason && ['blocked', 'captcha', 'budget'].includes(run.stopped_reason)
          ? t(`stoppedReason.${run.stopped_reason as 'blocked' | 'captcha' | 'budget'}`)
          : '—',
    },
    {
      key: 'rows',
      header: t('rows'),
      cell: (run) =>
        `${formatNumber(run.rows_read)} · ${formatNumber(run.rows_created)} · ${formatNumber(run.rows_review)}`,
    },
    { key: 'status', header: t('status'), cell: statusPill },
  ];
  return <DataTable caption={t('caption')} columns={columns} rows={runs} rowKey={(r) => r.id} />;
}

export function DegradedCallout({ runs }: { runs: SupplyRun[] }) {
  const t = useTranslations('backoffice.supplySources.degraded');
  const run = runs.find((r) => r.status === 'degraded');
  if (!run) return null;
  return (
    <Callout tone="attention" title={t('title')}>
      <p>
        {t('body', {
          when: formatDayTime(run.started_at),
          source: run.source,
          reason: run.error ?? '—',
        })}
      </p>
    </Callout>
  );
}
