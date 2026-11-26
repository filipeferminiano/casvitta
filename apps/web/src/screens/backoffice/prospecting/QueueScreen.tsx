'use client';

import {
  Badge,
  Button,
  Callout,
  Checkbox,
  EmptyState,
  Input,
  LoadingState,
  SegmentedControl,
  Select,
  Switch,
  Tooltip,
} from '@casvitta/ui';
import {
  BackofficePageHeader,
  Dialog,
  NeedsYouStrip,
  QuadrantTabs,
  Textarea,
  WhyHere,
  type NeedsYouItem,
} from '@casvitta/ui/backoffice';
import { Upload, X } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState } from 'react';

import {
  useAssignProspects,
  useParkProspects,
  useProspect,
  useQueue,
  type QueueFilters,
  type QueueItem,
  type QueueOut,
} from '@/lib/data/prospecting';
import { can, useStaffMe, useTeam } from '@/lib/data/staff';
import { formatNumber } from '@/lib/format';

import { formatDayTime, formatToday } from '../format';
import { IMPORT_PATH } from './ImportScreen';
import {
  CreciBadge,
  QUADRANTS,
  Quadrant,
  Score,
  formatPriority,
  initials,
  prospectPath,
} from './shared';

/** BO17 · Fila (docs/mockups/backoffice/17-prospecting-queue, -states). */

const PANEL_ID = 'prospect-queue-panel';
const PAGE = 50;
const LISTING_STEPS = [10, 50, 100];

export function QueueScreen() {
  const t = useTranslations('backoffice.prospecting.queue');
  const me = useStaffMe().data;
  const [filters, setFilters] = useState<QueueFilters>({ quadrant: 'close_now' });
  const query = useQueue(filters);
  const data = query.data;
  const canManage = can(me, 'prospecting.manage');
  const canWork = can(me, 'prospecting.work');
  const canImport = can(me, 'prospecting.import');
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [openId, setOpenId] = useState<string | null>(null);
  const set = (patch: Partial<QueueFilters>) => {
    setSelected(new Set());
    setFilters((f) => ({ ...f, offset: 0, ...patch }));
  };

  return (
    <div className="flex flex-col gap-5">
      <div>
        <p className="type-caption text-fg-muted">{t('breadcrumb', { date: formatToday() })}</p>
        <BackofficePageHeader
          title={t('title')}
          aside={
            canImport ? (
              <Button asChild variant="secondary">
                <Link href={IMPORT_PATH}>{t('import')}</Link>
              </Button>
            ) : null
          }
        />
      </div>

      {query.isPending ? (
        <LoadingState title={t('loading')} rows={6} />
      ) : !data ? null : !data.has_base ? (
        <NoBase canImport={canImport} />
      ) : data.scores.state === 'none' ? (
        <EmptyState title={t('waiting.title')} description={t('waiting.description')} />
      ) : (
        <>
          <DayLine data={data} filters={filters} onScope={(mine) => set({ mine })} />
          <Banners data={data} />
          <NeedsYou
            data={data}
            onInsufficient={() => set({ insufficient: true, holdout: false })}
          />
          {!canManage && !canWork ? (
            <p className="inline-flex w-fit items-center gap-2 rounded-pill bg-ink-100 px-3 py-1 type-caption text-ink-700">
              {t('readOnly')} · {t('readOnlyHelp')}
            </p>
          ) : null}
          <div
            className={
              openId ? 'grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]' : 'flex flex-col gap-5'
            }
          >
            <div className="flex min-w-0 flex-col gap-4">
              <Tabs data={data} filters={filters} onChange={(patch) => set(patch)} />
              <Filters filters={filters} onChange={set} />
              <Table
                data={data}
                filters={filters}
                selectable={canManage}
                selected={selected}
                onSelect={setSelected}
                openId={openId}
                onOpen={setOpenId}
                onClear={() =>
                  set({
                    neighborhood: undefined,
                    kind: undefined,
                    creci: undefined,
                    listings_min: undefined,
                    owner: undefined,
                    last_contact: undefined,
                    q: undefined,
                  })
                }
              />
              <Footer
                data={data}
                filters={filters}
                selected={selected}
                canManage={canManage}
                onPage={(offset) => setFilters((f) => ({ ...f, offset }))}
                onDone={() => setSelected(new Set())}
              />
            </div>
            {openId ? (
              <DetailPanel id={openId} canWork={canWork} onClose={() => setOpenId(null)} />
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ states

function NoBase({ canImport }: { canImport: boolean }) {
  const t = useTranslations('backoffice.prospecting.queue.empty');
  return (
    <EmptyState
      icon={<Upload aria-hidden className="size-5" />}
      title={t('title')}
      description={
        <>
          {t('description')}
          <br />
          <span className="type-caption">{t('steps')}</span>
        </>
      }
      actions={
        canImport ? (
          <Button asChild>
            <Link href={IMPORT_PATH}>{t('cta')}</Link>
          </Button>
        ) : null
      }
    />
  );
}

function DayLine({
  data,
  filters,
  onScope,
}: {
  data: QueueOut;
  filters: QueueFilters;
  onScope: (mine: boolean) => void;
}) {
  const t = useTranslations('backoffice.prospecting.queue');
  const tChannels = useTranslations('backoffice.prospecting.common.channels');
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="type-body-s">
        <strong>{t('day.label')}</strong> {t('day.closeNow', { count: data.day.close_now })} ·{' '}
        {t('day.replies', { count: data.day.replies_to_handle })}
        {data.day.sends.map((s) => (
          <span key={s.channel}>
            {' · '}
            {t('day.sends', {
              used: formatNumber(s.used),
              limit: formatNumber(s.limit),
              left: formatNumber(Math.max(0, s.limit - s.used)),
              channel: tChannels(s.channel),
            })}
          </span>
        ))}
      </p>
      <SegmentedControl
        label={t('scope.label')}
        value={filters.mine ? 'mine' : 'all'}
        onValueChange={(v) => onScope(v === 'mine')}
        options={[
          { value: 'mine', label: t('scope.mine') },
          { value: 'all', label: t('scope.all') },
        ]}
      />
    </div>
  );
}

function Banners({ data }: { data: QueueOut }) {
  const t = useTranslations('backoffice.prospecting.queue');
  return (
    <>
      {data.scores.state === 'stale' && data.scores.last_scored_at ? (
        <Callout tone="attention" title={t('stale.title')}>
          {t('stale.body', {
            when: formatDayTime(data.scores.last_scored_at),
            retry: data.scores.retry_at
              ? (formatDayTime(data.scores.retry_at).split(' ')[1] ?? '12h')
              : '12h',
          })}
        </Callout>
      ) : null}
      {data.reach_only ? (
        <Callout tone="attention" title={t('reachOnly.title')}>
          {t('reachOnly.body')}
        </Callout>
      ) : null}
    </>
  );
}

function NeedsYou({ data, onInsufficient }: { data: QueueOut; onInsufficient: () => void }) {
  const t = useTranslations('backoffice.prospecting.queue.needsYou');
  const n = data.needs_you;
  const items: NeedsYouItem[] = [];
  if (n.replies) {
    items.push({
      key: 'replies',
      title: t('replies', { count: n.replies }),
      detail: t('repliesDetail', { count: n.replies_overnight }),
    });
  }
  if (n.tasks_due_today) {
    items.push({
      key: 'tasks',
      title: t('tasks', { count: n.tasks_due_today }),
      detail: t('tasksDetail', { count: n.demos_today }),
    });
  }
  if (n.matches_to_review) {
    items.push({
      key: 'matches',
      title: t('matches', { count: n.matches_to_review }),
      detail: t('matchesDetail'),
    });
  }
  if (n.insufficient) {
    items.push({
      key: 'insufficient',
      title: t('insufficient', { count: n.insufficient }),
      detail: t('insufficientDetail'),
      action: { label: t('open'), onClick: onInsufficient },
    });
  }
  return <NeedsYouStrip label={t('label')} items={items} />;
}

function Tabs({
  data,
  filters,
  onChange,
}: {
  data: QueueOut;
  filters: QueueFilters;
  onChange: (patch: Partial<QueueFilters>) => void;
}) {
  const t = useTranslations('backoffice.prospecting');
  if (filters.insufficient) {
    return (
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="type-title">{t('queue.insufficientList')}</h2>
          <Button variant="secondary" size="sm" onClick={() => onChange({ insufficient: false })}>
            {t('queue.backToQuadrants')}
          </Button>
        </div>
        <p className="type-body-s text-fg-muted">{t('queue.insufficientHelp')}</p>
      </div>
    );
  }
  return (
    <QuadrantTabs
      label={t('queue.tabs')}
      panelId={PANEL_ID}
      current={filters.holdout ? '' : filters.quadrant}
      onChange={(key) => onChange({ quadrant: key as QueueFilters['quadrant'], holdout: false })}
      tabs={QUADRANTS.map((q) => ({
        key: q,
        label: t(`common.quadrants.${q}`),
        count: formatNumber(data.quadrants[q] ?? 0),
      }))}
      play={
        filters.holdout ? (
          t('queue.filters.holdoutHelp')
        ) : (
          <>
            <strong>Jogada:</strong> {t(`common.plays.${filters.quadrant}`)}
          </>
        )
      }
    />
  );
}

function Filters({
  filters,
  onChange,
}: {
  filters: QueueFilters;
  onChange: (patch: Partial<QueueFilters>) => void;
}) {
  const t = useTranslations('backoffice.prospecting.queue.filters');
  const tKinds = useTranslations('backoffice.prospecting.common.kinds');
  const team = useTeam().data ?? [];
  const [term, setTerm] = useState(filters.q ?? '');
  const [hood, setHood] = useState(filters.neighborhood ?? '');
  const ALL = 'all';
  return (
    <form
      aria-label={t('label')}
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        onChange({ q: term.trim() || undefined, neighborhood: hood.trim() || undefined });
      }}
    >
      <Input
        label={t('neighborhood')}
        placeholder={t('neighborhoodPlaceholder')}
        value={hood}
        onChange={(e) => setHood(e.target.value)}
        onBlur={() => onChange({ neighborhood: hood.trim() || undefined })}
        className="w-40"
      />
      <Select
        label={t('kind')}
        value={filters.kind ?? ALL}
        onValueChange={(v) => onChange({ kind: v === ALL ? undefined : (v as 'pf' | 'pj') })}
        options={[
          { value: ALL, label: t('kindAll') },
          { value: 'pf', label: tKinds('pf') },
          { value: 'pj', label: tKinds('pj') },
        ]}
        className="w-32"
      />
      <Select
        label={t('creci')}
        value={filters.creci ?? ALL}
        onValueChange={(v) =>
          onChange({ creci: v === ALL ? undefined : (v as 'pending' | 'confirmed') })
        }
        options={[
          { value: ALL, label: t('creciAll') },
          { value: 'pending', label: t('creciPending') },
          { value: 'confirmed', label: t('creciConfirmed') },
        ]}
        className="w-40"
      />
      <Select
        label={t('listings')}
        value={filters.listings_min !== undefined ? String(filters.listings_min) : ALL}
        onValueChange={(v) => onChange({ listings_min: v === ALL ? undefined : Number(v) })}
        options={[
          { value: ALL, label: t('listingsAll') },
          ...LISTING_STEPS.map((n) => ({
            value: String(n),
            label: t('listingsMin', { count: n }),
          })),
        ]}
        className="w-44"
      />
      <Select
        label={t('owner')}
        value={filters.owner ?? ALL}
        onValueChange={(v) => onChange({ owner: v === ALL ? undefined : v })}
        options={[
          { value: ALL, label: t('ownerAll') },
          ...team.filter((s) => s.active).map((s) => ({ value: s.id, label: s.name })),
        ]}
        className="w-44"
      />
      <Select
        label={t('lastContact')}
        value={filters.last_contact ?? ALL}
        onValueChange={(v) =>
          onChange({ last_contact: v === ALL ? undefined : (v as QueueFilters['last_contact']) })
        }
        options={[
          { value: ALL, label: t('lastContactAll') },
          ...(['never', '7d', '30d', 'older'] as const).map((v) => ({
            value: v,
            label: t(`lastContactOptions.${v}`),
          })),
        ]}
        className="w-44"
      />
      <Switch
        label={t('holdout')}
        checked={Boolean(filters.holdout)}
        onCheckedChange={(v) => onChange({ holdout: v, insufficient: false })}
      />
      <Input
        type="search"
        label={t('search')}
        className="ml-auto w-64 [&>label]:sr-only"
        placeholder={t('search')}
        value={term}
        onChange={(e) => setTerm(e.target.value)}
        onBlur={() => onChange({ q: term.trim() || undefined })}
      />
    </form>
  );
}

// ------------------------------------------------------------------ table

function useLastContact() {
  const t = useTranslations('backoffice.prospecting');
  return (item: QueueItem) => {
    if (!item.last_contact) return t('common.never');
    const days = Math.floor((Date.now() - new Date(item.last_contact.at).getTime()) / 86_400_000);
    const when = days <= 0 ? t('queue.ago.today') : t('queue.ago.days', { count: days });
    return item.last_contact.channel
      ? t('queue.lastContact', { when, channel: t(`common.channels.${item.last_contact.channel}`) })
      : when;
  };
}

function useWhy() {
  const t = useTranslations('backoffice.prospecting.queue.why');
  return (item: QueueItem) =>
    item.drivers.map((d) => {
      if (d.kind === 'e1') return t(`e1.${d.key}`);
      const pct =
        d.percentile !== null && d.percentile !== undefined ? Math.round(d.percentile) : '—';
      const value = d.value as unknown;
      if (d.key === 'inventory') return t('inventory', { value: Number(value ?? 0), pct });
      if (d.key === 'neighborhood_fit')
        return t('neighborhood_fit', { value: Array.isArray(value) ? value.join(' e ') : '', pct });
      if (d.key === 'velocity') return t('velocity', { value: Number(value ?? 0), pct });
      return t(d.key, { pct });
    });
}

function Table({
  data,
  filters,
  selectable,
  selected,
  onSelect,
  openId,
  onOpen,
  onClear,
}: {
  data: QueueOut;
  filters: QueueFilters;
  selectable: boolean;
  selected: Set<string>;
  onSelect: (s: Set<string>) => void;
  openId: string | null;
  onOpen: (id: string) => void;
  onClear: () => void;
}) {
  const t = useTranslations('backoffice.prospecting');
  const tq = useTranslations('backoffice.prospecting.queue');
  const lastContact = useLastContact();
  const why = useWhy();
  const items = data.items;
  const filtered = Boolean(
    filters.q ||
    filters.neighborhood ||
    filters.kind ||
    filters.creci ||
    filters.listings_min ||
    filters.owner ||
    filters.last_contact,
  );
  if (items.length === 0) {
    return (
      <div id={PANEL_ID} role="tabpanel" className="rounded-card border border-line bg-white p-8">
        <EmptyState
          title={tq('noMatch.title')}
          actions={
            filtered ? (
              <Button variant="ghost" onClick={onClear}>
                {tq('noMatch.clear')}
              </Button>
            ) : null
          }
        />
      </div>
    );
  }
  const allOnPage = items.every((i) => selected.has(i.id));
  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onSelect(next);
  };
  return (
    <div
      id={PANEL_ID}
      role="tabpanel"
      className="overflow-x-auto rounded-card border border-line bg-white"
    >
      <table className="w-full border-collapse type-body-s">
        <caption className="sr-only">{tq('title')}</caption>
        <thead className="bg-subtle text-left type-caption font-semibold">
          <tr>
            {selectable ? (
              <th scope="col" className="w-10 px-3 py-2">
                <Checkbox
                  label={<span className="sr-only">{tq('selectAll')}</span>}
                  checked={allOnPage}
                  onCheckedChange={(v) =>
                    onSelect(v ? new Set([...selected, ...items.map((i) => i.id)]) : new Set())
                  }
                />
              </th>
            ) : null}
            {(
              [
                'broker',
                'kind',
                'hoods',
                'listings',
                'score',
                'priority',
                'lastContact',
                'channels',
                'next',
                'owner',
              ] as const
            ).map((key) => (
              <th
                key={key}
                scope="col"
                className={`px-3 py-2 ${key === 'listings' || key === 'priority' ? 'text-right' : ''}`}
              >
                {tq(`columns.${key}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr
              key={item.id}
              className={`border-t border-line align-top ${openId === item.id ? 'bg-action-subtle' : ''}`}
            >
              {selectable ? (
                <td className="px-3 py-3">
                  <Checkbox
                    label={<span className="sr-only">{tq('selectRow', { name: item.name })}</span>}
                    checked={selected.has(item.id)}
                    onCheckedChange={() => toggle(item.id)}
                  />
                </td>
              ) : null}
              <th scope="row" className="px-3 py-3 text-left font-normal">
                <button
                  type="button"
                  onClick={() => onOpen(item.id)}
                  aria-expanded={openId === item.id}
                  className="text-left font-semibold text-fg-strong underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-focus"
                >
                  {item.name}
                </button>
                <div className="mt-1 flex flex-wrap gap-1">
                  <CreciBadge creci={item.creci} />
                  {item.holdout ? (
                    <span className="rounded-control border border-dashed border-ink-300 px-1.5 type-caption">
                      {t('common.holdout')}
                    </span>
                  ) : null}
                  {item.is_demo ? <Badge variant="demo">{t('common.demo')}</Badge> : null}
                </div>
                {item.kind === 'pj' && item.team_size ? (
                  <p className="type-caption text-fg-muted">
                    {t('common.teamSize', { count: item.team_size })}
                  </p>
                ) : item.agency_name ? (
                  <p className="type-caption text-fg-muted">{item.agency_name}</p>
                ) : null}
              </th>
              <td className="px-3 py-3">
                <span className="rounded-control bg-ink-100 px-1.5 type-caption text-ink-700">
                  {t(`common.kinds.${item.kind}`)}
                </span>
              </td>
              <td className="px-3 py-3">
                <ul className="flex flex-col gap-1">
                  {item.neighborhoods.slice(0, 2).map((n) => (
                    <li
                      key={n}
                      className="w-fit rounded-control border border-line px-1.5 type-caption"
                    >
                      {n}
                    </li>
                  ))}
                  {item.neighborhoods.length > 2 ? (
                    <li className="type-caption text-fg-muted">
                      {t('common.moreHoods', { count: item.neighborhoods.length - 2 })}
                    </li>
                  ) : null}
                </ul>
              </td>
              <td className="px-3 py-3 text-right font-mono tabular-nums">
                {item.active_listings !== null && item.active_listings !== undefined
                  ? formatNumber(item.active_listings)
                  : '—'}
              </td>
              <td className="px-3 py-3">
                <Score p={item.p} e={item.e} coverage={item.coverage} />
              </td>
              <td className="px-3 py-3 text-right">
                <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                  {formatPriority(item.priority)}
                  {item.drivers.length ? (
                    <Tooltip
                      label={tq('why.label', { name: item.name })}
                      content={
                        <WhyHere
                          title={tq('why.title')}
                          lines={why(item)}
                          footer={tq('why.footer', {
                            version: data.scores.model_version ?? '',
                            when: data.scores.last_scored_at
                              ? formatDayTime(data.scores.last_scored_at)
                              : '',
                          })}
                        />
                      }
                    />
                  ) : null}
                </span>
              </td>
              <td className="px-3 py-3">{lastContact(item)}</td>
              <td className="px-3 py-3">
                {item.channels.length
                  ? item.channels.map((c) => t(`common.channelsAvailable.${c}`)).join(' · ')
                  : '—'}
              </td>
              <td className="px-3 py-3">
                {item.next_step.kind === 'task'
                  ? item.next_step.due_at
                    ? tq('next.taskDue', {
                        title: item.next_step.title ?? '',
                        when: formatDayTime(item.next_step.due_at),
                      })
                    : tq('next.task', { title: item.next_step.title ?? '' })
                  : tq(`next.${item.next_step.kind}`)}
              </td>
              <td className="px-3 py-3">
                {item.owner ? (
                  <abbr
                    title={item.owner.name}
                    className="inline-flex size-7 items-center justify-center rounded-full bg-ink-100 type-caption font-semibold no-underline"
                  >
                    {initials(item.owner.name)}
                  </abbr>
                ) : (
                  '—'
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Footer({
  data,
  filters,
  selected,
  canManage,
  onPage,
  onDone,
}: {
  data: QueueOut;
  filters: QueueFilters;
  selected: Set<string>;
  canManage: boolean;
  onPage: (offset: number) => void;
  onDone: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.queue');
  const tCommon = useTranslations('backoffice.prospecting.common');
  const team = useTeam().data ?? [];
  const assign = useAssignProspects();
  const park = useParkProspects();
  const [dialog, setDialog] = useState<'assign' | 'park' | null>(null);
  const [owner, setOwner] = useState('');
  const [reason, setReason] = useState('');
  const offset = filters.offset ?? 0;
  const shown = formatNumber(Math.min(data.total, offset + data.items.length));
  const footer = filters.holdout ? 'footerHoldout' : data.reach_only ? 'footerReach' : 'footer';
  const ids = [...selected];
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="type-body-s text-fg-muted">
        {t(footer, { shown, total: formatNumber(data.total) })}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {offset > 0 ? (
          <Button variant="secondary" size="sm" onClick={() => onPage(Math.max(0, offset - PAGE))}>
            {t('previous')}
          </Button>
        ) : null}
        {offset + PAGE < data.total ? (
          <Button variant="secondary" size="sm" onClick={() => onPage(offset + PAGE)}>
            {t('next_page')}
          </Button>
        ) : null}
        {canManage ? (
          <>
            {ids.length ? (
              <span className="type-caption">{t('bulk.selected', { count: ids.length })}</span>
            ) : null}
            <Button variant="secondary" disabled={!ids.length} onClick={() => setDialog('assign')}>
              {t('bulk.assign')}
            </Button>
            <Button variant="secondary" disabled={!ids.length} onClick={() => setDialog('park')}>
              {t('bulk.park')}
            </Button>
          </>
        ) : null}
      </div>
      <Dialog
        open={dialog === 'assign'}
        onOpenChange={(open) => setDialog(open ? 'assign' : null)}
        title={t('bulk.assignTitle')}
        closeLabel={tCommon('close')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDialog(null)}>
              {tCommon('cancel')}
            </Button>
            <Button
              disabled={assign.isPending}
              onClick={() =>
                assign.mutate(
                  { ids, ownerId: owner || null },
                  {
                    onSuccess: () => {
                      setDialog(null);
                      onDone();
                    },
                  },
                )
              }
            >
              {assign.isPending ? tCommon('saving') : tCommon('save')}
            </Button>
          </>
        }
      >
        <Select
          label={t('bulk.assignTo')}
          value={owner || 'nobody'}
          onValueChange={(v) => setOwner(v === 'nobody' ? '' : v)}
          options={[
            { value: 'nobody', label: t('bulk.nobody') },
            ...team.filter((s) => s.active).map((s) => ({ value: s.id, label: s.name })),
          ]}
        />
        {assign.isError ? (
          <p role="alert" className="mt-2 type-caption text-danger">
            {tCommon('error')}
          </p>
        ) : null}
      </Dialog>
      <Dialog
        open={dialog === 'park'}
        onOpenChange={(open) => setDialog(open ? 'park' : null)}
        title={t('bulk.parkTitle')}
        description={t('bulk.parkHelp')}
        closeLabel={tCommon('close')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDialog(null)}>
              {tCommon('cancel')}
            </Button>
            <Button
              disabled={reason.trim().length < 5 || park.isPending}
              onClick={() =>
                park.mutate(
                  { ids, reason: reason.trim() },
                  {
                    onSuccess: () => {
                      setDialog(null);
                      setReason('');
                      onDone();
                    },
                  },
                )
              }
            >
              {t('bulk.park')}
            </Button>
          </>
        }
      >
        <Textarea
          label={t('bulk.parkReason')}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </Dialog>
    </div>
  );
}

// ------------------------------------------------------------------ detail panel

function DetailPanel({
  id,
  canWork,
  onClose,
}: {
  id: string;
  canWork: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting');
  const td = useTranslations('backoffice.prospecting.queue.detail');
  const tTypes = useTranslations('backoffice.prospecting.prospect.timeline.types');
  const prospect = useProspect(id).data;
  if (!prospect)
    return <aside aria-busy className="rounded-card border border-line bg-white p-5" />;
  const phone = prospect.contact_points.find((c) => c.channel !== 'email');
  const inventory = prospect.score?.p_components.inventory as { value?: number | null } | undefined;
  const listings = inventory?.value;
  const task = prospect.tasks.find((x) => !x.completed_at);
  const events = prospect.timeline
    .filter((e) => !['scored', 'enriched', 'contact_revealed'].includes(e.type))
    .slice(0, 3);
  return (
    <aside
      aria-label={td('label', { name: prospect.name })}
      className="flex h-fit flex-col gap-4 rounded-card border border-line bg-white p-5"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="type-title">{prospect.name}</h2>
          <div className="mt-1 flex gap-1">
            <CreciBadge creci={prospect.creci} />
            <span className="rounded-control bg-ink-100 px-1.5 type-caption text-ink-700">
              {t(`common.kinds.${prospect.kind}`)}
            </span>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={td('close')}
          className="inline-flex size-11 items-center justify-center rounded-control focus-visible:outline-2 focus-visible:outline-focus"
        >
          <X aria-hidden className="size-4" />
        </button>
      </div>
      {prospect.score ? (
        <>
          <Score
            p={prospect.score.p}
            e={prospect.score.e}
            coverage={prospect.score.coverage}
            quadrant={prospect.quadrant}
          />
          <p className="font-mono type-caption text-fg-muted">
            {td('priority', { priority: formatPriority(prospect.score.priority) })}
            {prospect.neighborhoods.length ? ` · ${prospect.neighborhoods.join(', ')}` : ''}
            {listings !== null && listings !== undefined
              ? ` · ${td('listings', { count: listings })}`
              : ''}
          </p>
        </>
      ) : (
        <Quadrant quadrant={prospect.quadrant} />
      )}
      <dl className="flex flex-col">
        {[
          [td('phone'), phone?.masked ?? '—'],
          [td('status'), t(`common.statuses.${prospect.status}`)],
          [td('owner'), prospect.owner?.name ?? td('noOwner')],
        ].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3 border-b border-line py-2.5">
            <dt>{label}</dt>
            <dd className="font-semibold text-fg-strong">{value}</dd>
          </div>
        ))}
      </dl>
      <section>
        <h3 className="type-body-s font-semibold">{td('events')}</h3>
        {events.length ? (
          <ul className="mt-1">
            {events.map((e) => (
              <li key={e.id} className="flex gap-3 border-b border-line py-2 type-caption">
                <span className="w-24 shrink-0 font-mono text-fg-muted">
                  {formatDayTime(e.created_at)}
                </span>
                <span>
                  {tTypes(e.type, {
                    ...(e.payload as Record<string, string>),
                    title: String(e.payload.title ?? ''),
                    source: String(e.payload.source ?? ''),
                    count: Number(e.payload.records ?? 0),
                    p: String(e.payload.p ?? ''),
                    e: String(e.payload.e ?? ''),
                    quadrant: '',
                  })}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="type-caption text-fg-muted">{td('noEvents')}</p>
        )}
      </section>
      {task ? (
        <div className="flex justify-between rounded-card border border-line px-3 py-2 type-body-s">
          <span>{task.title}</span>
          <span className="font-mono">{task.due_at ? formatDayTime(task.due_at) : ''}</span>
        </div>
      ) : null}
      <Button asChild>
        <Link href={prospectPath(prospect.id)}>{td('open360')}</Link>
      </Button>
      {canWork ? (
        <Button asChild variant="secondary">
          <Link href={`${prospectPath(prospect.id)}#tarefas`}>{td('createTask')}</Link>
        </Button>
      ) : null}
    </aside>
  );
}
