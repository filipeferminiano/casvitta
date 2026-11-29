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
  SegmentedControl,
  Select,
  StatusPill,
  filterChipClass,
  type DataTableColumn,
} from '@casvitta/ui';
import { BackofficePageHeader, Dialog, FileDropZone, Textarea } from '@casvitta/ui/backoffice';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent, type ReactNode } from 'react';

import { can, useStaffMe } from '@/lib/data/staff';
import {
  useAddTarget,
  useImportDemandCsv,
  useRecomputeTargets,
  useSetTargetStatus,
  useSupplyDemand,
  useSupplyTargets,
  useTargetHistory,
  type DemandStatus,
  type SupplyTarget,
  type SupplyTargetPage,
  type TargetFilters,
  type TargetStatus,
  type TargetTransaction,
} from '@/lib/data/supply';
import { formatNumber } from '@/lib/format';
import { StaffApiError } from '@/lib/staff-api';

import { formatIsoDay } from '../bank-listings';
import { formatDayTime } from '../format';
import {
  formatDecimal,
  priorityParts,
  resumeStatus,
  toPageUrl,
  transactionFromLink,
  yesterdayIso,
} from './targets';

const STATUSES = ['active', 'manual', 'paused'] as const satisfies readonly TargetStatus[];
const TRANSACTIONS = ['sale', 'rent', 'both'] as const satisfies readonly TargetTransaction[];
const ALL = 'all';
const CSV_MAX_BYTES = 5_000_000;
const STATUS_TONE = { active: 'success', manual: 'info', paused: 'neutral' } as const;

type Notice = { tone: 'info' | 'risk'; text: string } | null;

function apiMessage(error: unknown): string | null {
  return error instanceof StaffApiError ? error.message : null;
}

/**
 * BO32 · Ruas-alvo (docs/mockups/backoffice/32-target-streets*). Streets where Google already
 * shows our pages and supply is short, from Search Console demand; staff add, pause and resume
 * them and upload the "Páginas" export while the API is not connected. Lacuna follows the brief
 * (demand and < 3 client listings), not the mockup's manual rows (docs/mockups/DEVIATIONS.md).
 */
export function TargetStreetsScreen() {
  const t = useTranslations('backoffice.supply');
  const tShell = useTranslations('backoffice.shell');
  const me = useStaffMe().data;
  const [filters, setFilters] = useState<TargetFilters>({ gap: false });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dialog, setDialog] = useState<
    { kind: 'add' } | { kind: 'csv' } | { kind: 'status'; target: SupplyTarget } | null
  >(null);
  const [notice, setNotice] = useState<Notice>(null);
  const targets = useSupplyTargets(filters);
  const demand = useSupplyDemand();
  const recompute = useRecomputeTargets();

  if (me && !can(me, 'supply.view')) {
    return (
      <>
        <BackofficePageHeader title={t('title')} />
        <EmptyState title={t('noAccessTitle')} description={t('noAccessBody')} />
      </>
    );
  }
  const manage = can(me, 'supply.manage');
  const page = targets.data;
  const selected = page?.items.find((item) => item.id === selectedId) ?? null;

  const runRecompute = async () => {
    setNotice(null);
    try {
      const r = await recompute.mutateAsync();
      setNotice({
        tone: 'info',
        text: t('recomputed', { created: r.created, updated: r.updated, dropped: r.dropped }),
      });
    } catch (error) {
      setNotice({ tone: 'risk', text: apiMessage(error) ?? t('errorBody') });
    }
  };

  return (
    <>
      <BackofficePageHeader
        date={t('breadcrumb', { group: tShell('groups.supply') })}
        title={t('title')}
        description={t('description')}
        aside={
          manage ? (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => setDialog({ kind: 'csv' })}>
                {t('actions.upload')}
              </Button>
              <Button variant="secondary" loading={recompute.isPending} onClick={runRecompute}>
                {t('actions.recompute')}
              </Button>
              <Button onClick={() => setDialog({ kind: 'add' })}>{t('actions.add')}</Button>
            </div>
          ) : null
        }
      />
      <div className="flex flex-col gap-5">
        {page && demand.data ? <DataLine page={page} demand={demand.data} /> : null}
        <FilterBar filters={filters} onChange={setFilters} />
        {notice ? (
          <Callout tone={notice.tone} className="max-w-3xl">
            <p role="status">{notice.text}</p>
          </Callout>
        ) : null}
        {targets.isPending || demand.isPending ? (
          <LoadingState title={t('loading')} />
        ) : targets.isError || demand.isError ? (
          <ErrorState
            title={t('errorTitle')}
            stillWorks={t('errorBody')}
            primaryAction={
              <Button onClick={() => (targets.refetch(), demand.refetch())}>
                {t('actions.close')}
              </Button>
            }
          />
        ) : page && page.items.length > 0 ? (
          <>
            <TargetsTable page={page} selectedId={selectedId} onSelect={setSelectedId} />
            {page.total > page.items.length ? (
              <p className="type-body-s text-fg-muted">
                {t('table.more', {
                  shown: formatNumber(page.items.length),
                  total: formatNumber(page.total),
                })}
              </p>
            ) : null}
            <div className="grid items-start gap-5 xl:grid-cols-2">
              <HowToRead threshold={page.threshold} />
              {selected ? (
                <TargetDetail
                  target={selected}
                  page={page}
                  manage={manage}
                  onClose={() => setSelectedId(null)}
                  onStatus={() => setDialog({ kind: 'status', target: selected })}
                />
              ) : null}
            </div>
            <p className="type-body-s text-fg-muted">
              {t('footnote', { count: formatNumber(page.threshold) })}
            </p>
          </>
        ) : (
          <EmptyTargets
            filters={filters}
            demand={demand.data}
            threshold={page?.threshold ?? 0}
            manage={manage}
            onUpload={() => setDialog({ kind: 'csv' })}
          />
        )}
      </div>
      {dialog?.kind === 'add' ? (
        <AddTargetDialog
          onClose={() => setDialog(null)}
          onDone={(text) => setNotice({ tone: 'info', text })}
        />
      ) : null}
      {dialog?.kind === 'csv' ? (
        <CsvDialog
          onClose={() => setDialog(null)}
          onDone={(text) => setNotice({ tone: 'info', text })}
        />
      ) : null}
      {dialog?.kind === 'status' && page ? (
        <StatusDialog
          target={dialog.target}
          threshold={page.threshold}
          onClose={() => setDialog(null)}
        />
      ) : null}
    </>
  );
}

// ------------------------------------------------------------------ header line and filters

export function DataLine({ page, demand }: { page: SupplyTargetPage; demand: DemandStatus }) {
  const t = useTranslations('backoffice.supply.header');
  const bold = (chunks: ReactNode) => <strong className="tabular">{chunks}</strong>;
  const source = demand.gsc_enabled
    ? { tone: 'success' as const, text: t('gscConnected') }
    : demand.newest_csv_day
      ? {
          tone: 'attention' as const,
          text: t('usingCsv', { date: formatIsoDay(demand.newest_csv_day) }),
        }
      : { tone: 'neutral' as const, text: t('noSource') };
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-2 type-body-s text-fg">
      {page.window_end ? (
        <span>{t.rich('dataUntil', { date: formatIsoDay(page.window_end), b: bold })}</span>
      ) : null}
      <span aria-hidden="true">·</span>
      <span>{t.rich('threshold', { count: formatNumber(page.threshold), b: bold })}</span>
      <StatusPill tone={source.tone}>{source.text}</StatusPill>
    </p>
  );
}

export function FilterBar({
  filters,
  onChange,
}: {
  filters: TargetFilters;
  onChange: (filters: TargetFilters) => void;
}) {
  const t = useTranslations('backoffice.supply');
  return (
    <div role="group" aria-label={t('filters.label')} className="flex flex-wrap items-end gap-3">
      <div className="w-56">
        <Select
          label={<span className="sr-only">{t('filters.status')}</span>}
          value={filters.status ?? ALL}
          onValueChange={(value) =>
            onChange({ ...filters, status: value === ALL ? undefined : (value as TargetStatus) })
          }
          options={[
            { value: ALL, label: t('filters.statusAll') },
            ...STATUSES.map((s) => ({ value: s, label: t(`status.${s}`) })),
          ]}
        />
      </div>
      <button
        type="button"
        aria-pressed={filters.gap}
        className={filterChipClass(filters.gap)}
        onClick={() => onChange({ ...filters, gap: !filters.gap })}
      >
        {t('filters.gapOnly')}
      </button>
    </div>
  );
}

// ------------------------------------------------------------------ table

export function GapBadge() {
  const t = useTranslations('backoffice.supply');
  return (
    <span className="inline-flex items-center rounded-control border border-attention-line bg-attention-subtle px-1.5 py-0.5 text-[12px] leading-4 font-semibold text-attention-fg">
      {t('gap')}
    </span>
  );
}

export function TargetStatusPill({ status }: { status: TargetStatus }) {
  const t = useTranslations('backoffice.supply.status');
  return <StatusPill tone={STATUS_TONE[status]}>{t(status)}</StatusPill>;
}

export function TargetsTable({
  page,
  selectedId,
  onSelect,
}: {
  page: SupplyTargetPage;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const t = useTranslations('backoffice.supply');
  const columns: DataTableColumn<SupplyTarget>[] = [
    {
      key: 'street',
      header: t('table.street'),
      cell: (row) => (
        <button
          type="button"
          aria-pressed={row.id === selectedId}
          aria-label={t('table.openDetail', {
            street: row.street_name,
            transaction: t(`transaction.${row.transaction}`),
          })}
          onClick={() => onSelect(row.id)}
          className="flex min-h-11 flex-col items-start rounded-control text-left focus-visible:outline-2 focus-visible:outline-focus"
        >
          <span className="font-semibold text-fg-strong underline-offset-4 hover:underline">
            {row.street_name}
          </span>
          <span className="type-body-s text-fg-muted">{row.neighborhood_name}</span>
        </button>
      ),
    },
    {
      key: 'tx',
      header: t('table.transaction'),
      cell: (row) => t(`transaction.${row.transaction}`),
    },
    {
      key: 'status',
      header: t('table.status'),
      cell: (row) => <TargetStatusPill status={row.status} />,
    },
    {
      key: 'impressions',
      header: t('table.impressions'),
      numeric: true,
      cell: (row) => formatNumber(row.impressions_28d),
    },
    {
      key: 'clicks',
      header: t('table.clicks'),
      numeric: true,
      cell: (row) => formatNumber(row.clicks_28d),
    },
    {
      key: 'position',
      header: t('table.position'),
      numeric: true,
      cell: (row) => (row.avg_position === null ? '—' : formatDecimal(row.avg_position, 1)),
    },
    {
      key: 'client',
      header: t('table.client'),
      numeric: true,
      cell: (row) => formatNumber(row.client_live),
    },
    {
      key: 'indexed',
      header: t('table.indexed'),
      numeric: true,
      cell: (row) => formatNumber(row.indexed_live),
    },
    {
      key: 'priority',
      header: t('table.priority'),
      numeric: true,
      cell: (row) => formatNumber(Math.round(row.priority)),
    },
    { key: 'gap', header: t('table.gap'), cell: (row) => (row.gap ? <GapBadge /> : null) },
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

// ------------------------------------------------------------------ side panels

function HowToRead({ threshold }: { threshold: number }) {
  const t = useTranslations('backoffice.supply.howTo');
  return (
    <Panel title={t('title')} as="h2">
      <ul className="flex flex-col gap-2 type-body">
        {(['active', 'manual', 'paused', 'indexed'] as const).map((key) => (
          <li key={key} className="flex gap-3">
            <span aria-hidden="true" className="text-fg-muted">
              –
            </span>
            {t(key, { count: formatNumber(threshold) })}
          </li>
        ))}
      </ul>
      <p className="mt-4 type-body-s text-fg-muted">{t('pick')}</p>
    </Panel>
  );
}

export function TargetDetail({
  target,
  page,
  manage,
  onClose,
  onStatus,
}: {
  target: SupplyTarget;
  page: SupplyTargetPage;
  manage: boolean;
  onClose: () => void;
  onStatus: () => void;
}) {
  const t = useTranslations('backoffice.supply');
  const parts = priorityParts(target);
  const manualFloor = target.status === 'manual' && parts.impressions > target.impressions_28d;
  return (
    <Panel
      as="h2"
      title={t('detail.title', {
        street: target.street_name,
        transaction: t(`transaction.${target.transaction}`),
      })}
      aside={
        <Button variant="ghost" size="sm" onClick={onClose}>
          {t('actions.close')}
        </Button>
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-2">
          <div className="flex gap-2">
            <TargetStatusPill status={target.status} />
            {target.gap ? <GapBadge /> : null}
          </div>
          {parts.windowStart && parts.windowEnd ? (
            <p className="type-body-s text-fg-muted">
              {t('detail.window', {
                neighborhood: target.neighborhood_name,
                start: formatIsoDay(parts.windowStart),
                end: formatIsoDay(parts.windowEnd),
              })}
            </p>
          ) : null}
        </div>
        <PriorityBreakdown
          target={target}
          goal={page.listings_per_street}
          impressionsLabel={
            manualFloor
              ? t('detail.impressionsManual', { count: formatNumber(parts.impressions) })
              : t('detail.impressions')
          }
        />
        <section className="flex flex-col gap-2">
          <h3 className="type-title">{t('detail.pagesTitle', { count: parts.pages.length })}</h3>
          {parts.pages.length ? (
            <ul className="flex flex-col gap-1.5 font-mono text-[13px] break-all">
              {parts.pages.map((path) => (
                <li key={path}>{path}</li>
              ))}
            </ul>
          ) : (
            <p className="type-body-s text-fg-muted">{t('detail.noPages')}</p>
          )}
        </section>
        <StatusHistory target={target} />
        {manage ? (
          <div>
            <Button variant="secondary" onClick={onStatus}>
              {target.status === 'paused' ? t('actions.resume') : t('actions.pause')}
            </Button>
          </div>
        ) : null}
      </div>
    </Panel>
  );
}

export function PriorityBreakdown({
  target,
  goal,
  impressionsLabel,
}: {
  target: SupplyTarget;
  goal: number;
  impressionsLabel: string;
}) {
  const t = useTranslations('backoffice.supply.detail');
  const parts = priorityParts(target);
  const rows: [string, string][] = [
    [impressionsLabel, formatNumber(parts.impressions)],
    [
      target.avg_position === null
        ? t('weightNoData')
        : t('weight', { position: formatDecimal(target.avg_position, 1) }),
      formatDecimal(parts.weight, 1),
    ],
    [t('gap', { live: parts.liveTotal, goal }), formatDecimal(parts.gap, 3)],
  ];
  return (
    <section className="flex flex-col gap-2">
      <h3 className="type-title">{t('howTitle')}</h3>
      <table className="w-full border-collapse type-body-s">
        <thead>
          <tr className="border-b border-line text-left text-fg-muted">
            <th scope="col" className="py-2 font-medium">
              {t('part')}
            </th>
            <th scope="col" className="py-2 text-right font-medium">
              {t('value')}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label} className="border-b border-line">
              <th scope="row" className="py-2 text-left font-normal">
                {label}
              </th>
              <td className="py-2 text-right font-mono tabular">{value}</td>
            </tr>
          ))}
          <tr>
            <th scope="row" className="py-2 text-left font-semibold">
              {t('priority')}
            </th>
            <td className="py-2 text-right font-mono font-semibold tabular">
              {formatNumber(Math.round(target.priority))}
            </td>
          </tr>
        </tbody>
      </table>
      <p className="type-body-s text-fg-muted">{t('formula', { goal })}</p>
    </section>
  );
}

function StatusHistory({ target }: { target: SupplyTarget }) {
  const t = useTranslations('backoffice.supply');
  const history = useTargetHistory(target.id);
  return (
    <section className="flex flex-col gap-2">
      <h3 className="type-title">{t('detail.historyTitle')}</h3>
      <ul className="flex flex-col divide-y divide-line border-t border-line type-body-s">
        {target.computed_at ? (
          <li className="flex gap-4 py-2">
            <span className="w-24 shrink-0 font-mono text-fg-muted">
              {formatDayTime(target.computed_at)}
            </span>
            <span>{t('detail.recomputed')}</span>
          </li>
        ) : null}
        {history.isPending ? (
          <li className="py-2 text-fg-muted">{t('detail.historyLoading')}</li>
        ) : history.data?.length ? (
          history.data.map((item) => (
            <li key={`${item.occurred_at}-${item.action}`} className="flex gap-4 py-2">
              <span className="w-24 shrink-0 font-mono text-fg-muted">
                {formatDayTime(item.occurred_at)}
              </span>
              <span className="flex flex-col">
                <span>
                  {item.action === 'supply.target_added'
                    ? t('detail.historyAdded', { name: item.actor_name })
                    : t('detail.historyChanged', {
                        status: item.after ? t(`status.${item.after as TargetStatus}`) : '—',
                        name: item.actor_name,
                      })}
                </span>
                {item.reason ? (
                  <span className="text-fg-muted">
                    {t('detail.historyReason', { reason: item.reason })}
                  </span>
                ) : null}
              </span>
            </li>
          ))
        ) : (
          <li className="py-2 text-fg-muted">{t('detail.noHistory')}</li>
        )}
      </ul>
    </section>
  );
}

// ------------------------------------------------------------------ empty states

export function EmptyTargets({
  filters,
  demand,
  threshold,
  manage,
  onUpload,
}: {
  filters: TargetFilters;
  demand: DemandStatus | undefined;
  threshold: number;
  manage: boolean;
  onUpload: () => void;
}) {
  const t = useTranslations('backoffice.supply');
  const [help, setHelp] = useState(false);
  if (filters.gap) {
    return <EmptyState title={t('empty.noGapTitle')} description={t('empty.noGapBody')} />;
  }
  if (filters.status) {
    return <EmptyState title={t('empty.noStatusTitle')} description={t('empty.noStatusBody')} />;
  }
  if (!demand || demand.page_rows === 0) {
    return (
      <EmptyState
        title={t('empty.noDataTitle')}
        description={
          <>
            {t('empty.noDataBody')}
            {help ? <span className="mt-3 block">{t('empty.connectHelp')}</span> : null}
          </>
        }
        actions={
          <>
            {manage ? <Button onClick={onUpload}>{t('actions.upload')}</Button> : null}
            <Button variant="secondary" aria-expanded={help} onClick={() => setHelp(!help)}>
              {t('empty.howToConnect')}
            </Button>
          </>
        }
      />
    );
  }
  return (
    <EmptyState
      title={t('empty.noTargetsTitle', { count: formatNumber(threshold) })}
      description={t('empty.noTargetsBody')}
    />
  );
}

// ------------------------------------------------------------------ dialogs

export function AddTargetDialog({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: (text: string) => void;
}) {
  const t = useTranslations('backoffice.supply');
  const add = useAddTarget();
  const [link, setLink] = useState('');
  const [transaction, setTransaction] = useState<TargetTransaction>('both');
  const [touched, setTouched] = useState(false);
  const [reason, setReason] = useState('');
  const error = apiMessage(add.error);

  const onLink = (value: string) => {
    setLink(value);
    const read = transactionFromLink(value);
    if (read && !touched) setTransaction(read);
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await add.mutateAsync({ pageUrl: toPageUrl(link), transaction, reason: reason.trim() });
      const street = link.trim().split('/').filter(Boolean).pop() ?? link;
      onDone(t('addDialog.done', { street }));
      onClose();
    } catch {
      // The API's message is shown under the link field.
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t('addDialog.title')}
      closeLabel={t('actions.close')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Input
          label={t('addDialog.link')}
          placeholder={t('addDialog.linkPlaceholder')}
          required
          value={link}
          onChange={(e) => onLink(e.target.value)}
          error={error ?? undefined}
        />
        <div className="flex flex-col gap-1.5">
          <span className="type-body-s font-semibold">{t('addDialog.transaction')}</span>
          <SegmentedControl
            label={t('addDialog.transaction')}
            value={transaction}
            onValueChange={(value) => {
              setTouched(true);
              setTransaction(value as TargetTransaction);
            }}
            options={TRANSACTIONS.map((tx) => ({ value: tx, label: t(`transactionOption.${tx}`) }))}
          />
          <span className="type-body-s text-fg-muted">{t('addDialog.transactionHelp')}</span>
        </div>
        <Input
          label={t('addDialog.reason')}
          placeholder={t('addDialog.reasonPlaceholder')}
          help={t('addDialog.reasonHelp')}
          required
          minLength={3}
          maxLength={200}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <div className="flex gap-2">
          <Button type="submit" loading={add.isPending}>
            {t('addDialog.submit')}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('actions.cancel')}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export function StatusDialog({
  target,
  threshold,
  onClose,
}: {
  target: SupplyTarget;
  threshold: number;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.supply');
  const setStatus = useSetTargetStatus();
  const [reason, setReason] = useState('');
  const pausing = target.status !== 'paused';
  const names = { street: target.street_name, transaction: t(`transaction.${target.transaction}`) };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await setStatus.mutateAsync({
        id: target.id,
        status: pausing ? 'paused' : resumeStatus(target, threshold),
        reason: reason.trim(),
      });
      onClose();
    } catch {
      // Shown below.
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={pausing ? t('statusDialog.pauseTitle', names) : t('statusDialog.resumeTitle', names)}
      description={pausing ? t('statusDialog.pauseDescription') : undefined}
      closeLabel={t('actions.close')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Textarea
          label={t('statusDialog.reason')}
          placeholder={
            pausing ? t('statusDialog.pausePlaceholder') : t('statusDialog.resumePlaceholder')
          }
          help={t('statusDialog.reasonHelp')}
          required
          minLength={3}
          maxLength={200}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        {setStatus.error ? (
          <p className="type-body-s text-danger">{apiMessage(setStatus.error) ?? t('errorBody')}</p>
        ) : null}
        <div className="flex gap-2">
          <Button type="submit" loading={setStatus.isPending}>
            {pausing ? t('actions.pause') : t('actions.resume')}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('actions.cancel')}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export function CsvDialog({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: (text: string) => void;
}) {
  const t = useTranslations('backoffice.supply');
  const upload = useImportDemandCsv();
  const [file, setFile] = useState<File | null>(null);
  const [periodEnd, setPeriodEnd] = useState(yesterdayIso());
  const [days, setDays] = useState('28');
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) return;
    try {
      const result = await upload.mutateAsync({
        file,
        periodEnd,
        periodDays: Number(days) || 28,
      });
      onDone(t('csvDialog.done', { count: result.rows }));
      onClose();
    } catch {
      // Shown below.
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t('csvDialog.title')}
      closeLabel={t('actions.close')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <ul className="flex flex-col gap-1 type-body-s">
          <li>– {t('csvDialog.step1')}</li>
          <li>– {t('csvDialog.step2')}</li>
        </ul>
        <FileDropZone
          title={t('csvDialog.drop')}
          chooseLabel={t('csvDialog.choose')}
          orLabel={t('csvDialog.or')}
          limitLabel={t('csvDialog.limit')}
          accept=".csv,text/csv"
          maxBytes={CSV_MAX_BYTES}
          file={file}
          fileLabel={(f) =>
            `${f.name} · ${formatNumber(Math.max(1, Math.round(f.size / 1024)))} KB`
          }
          error={upload.error ? (apiMessage(upload.error) ?? t('errorBody')) : undefined}
          tooLargeLabel={t('csvDialog.tooLarge')}
          wrongTypeLabel={t('csvDialog.wrongType')}
          onFile={(f) => {
            upload.reset();
            setFile(f);
          }}
        />
        <div className="grid grid-cols-2 gap-3">
          <Input
            type="date"
            label={t('csvDialog.periodEnd')}
            required
            value={periodEnd}
            onChange={(e) => setPeriodEnd(e.target.value)}
          />
          <Input
            type="number"
            label={t('csvDialog.days')}
            required
            min={1}
            max={93}
            value={days}
            onChange={(e) => setDays(e.target.value)}
          />
        </div>
        <p className="type-body-s text-fg-muted">{t('csvDialog.defaults')}</p>
        <Button type="submit" loading={upload.isPending} disabled={!file}>
          {t('csvDialog.submit')}
        </Button>
      </form>
    </Dialog>
  );
}
