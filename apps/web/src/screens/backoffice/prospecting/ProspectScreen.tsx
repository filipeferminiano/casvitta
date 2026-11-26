'use client';

import {
  Badge,
  Button,
  Callout,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  EmptyState,
  Input,
  LoadingState,
  Panel,
  SegmentedControl,
  Select,
} from '@casvitta/ui';
import {
  ActorBadge,
  Dialog,
  EnrichmentSourceTable,
  ScoreBreakdownTable,
  Textarea,
  type ActorKind,
} from '@casvitta/ui/backoffice';
import { formatBRL } from '@casvitta/ui';
import { MoreHorizontal, Phone } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState, type ReactNode } from 'react';

import {
  revealProspectContact,
  useAddEnrichment,
  useAddProspectNote,
  useAssignProspects,
  useCompleteProspectTask,
  useCreateProspectTask,
  useLogProspectEvent,
  useProspect,
  useRescoreProspect,
  useReviewEnrichment,
  useSetQuadrant,
  useSuppressProspect,
  type EventChannel,
  type LoggableEvent,
  type ManualField,
  type ProspectOut,
  type Quadrant as QuadrantKey,
} from '@/lib/data/prospecting';
import { can, useStaffMe } from '@/lib/data/staff';
import { formatDate, formatNumber } from '@/lib/format';

import { formatDayTime } from '../format';
import { PORTALS, latestCounts, parseCount, portalSearchUrl, portalSourceLabel } from './portals';
import { isReauthCancelled, useSensitive } from '../ReauthProvider';
import {
  CreciBadge,
  QUADRANTS,
  QUEUE_PATH,
  Quadrant,
  Score,
  formatConfidence,
  formatPriority,
  formatShare,
  initials,
} from './shared';

/** BO18 · Corretor 360 (docs/mockups/backoffice/18-prospect-360, -states). */

type Prospect = ProspectOut;
type Dialogs = 'event' | 'task' | 'quadrant' | 'suppress' | 'enrichment' | null;
const EVENT_TYPES: LoggableEvent[] = [
  'call_logged',
  'linkedin_logged',
  'replied',
  'positive_reply',
  'demo_booked',
  'demo_attended',
  'first_listing',
  'ten_listings',
];
const EVENT_CHANNELS: EventChannel[] = ['phone', 'email', 'whatsapp', 'linkedin', 'web'];
const MESSAGE_TYPES = new Set([
  'draft_created',
  'message_sent',
  'message_blocked',
  'opened',
  'clicked',
  'replied',
  'positive_reply',
]);
const P_ORDER = [
  'inventory',
  'neighborhood_fit',
  'segment_fit',
  'scale',
  'velocity',
  'uniqueness',
] as const;
const MANUAL_FIELDS: ManualField[] = [
  'active_listings',
  'new_listings_30d',
  'median_price_cents',
  'exclusive_share',
  'instagram_followers',
  'website',
  'linkedin',
  'warm_path',
  'creci_status',
  'creci_number',
];

export function ProspectScreen({ id }: { id: string }) {
  const t = useTranslations('backoffice.prospecting.prospect');
  const me = useStaffMe().data;
  const query = useProspect(id);
  const [dialog, setDialog] = useState<Dialogs>(null);
  const prospect = query.data;
  if (query.isPending) return <LoadingState title={t('title')} rows={6} />;
  if (!prospect) return <EmptyState title={t('notFound')} />;
  const perms = {
    work: can(me, 'prospecting.work'),
    manage: can(me, 'prospecting.manage'),
    review: can(me, 'prospecting.review_matches'),
    reveal: can(me, 'prospecting.reveal'),
    admin: can(me, 'prospecting.admin'),
  };
  const closed = prospect.status === 'suppressed' || prospect.status === 'converted';

  return (
    <div className="flex flex-col gap-5">
      <div>
        <p className="type-caption text-fg-muted">
          <Link href={QUEUE_PATH} className="underline-offset-4 hover:underline">
            {t('breadcrumb', { name: prospect.name })}
          </Link>
        </p>
        <h1 className="type-display-l">{t('title')}</h1>
      </div>
      <Banners prospect={prospect} canReview={perms.review} />
      <Header
        prospect={prospect}
        perms={perms}
        closed={closed}
        meId={me?.id ?? null}
        onDialog={setDialog}
      />
      {!perms.work && !perms.manage ? (
        <p className="type-caption text-fg-muted">{t('readOnly')}</p>
      ) : null}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <ScorePanel prospect={prospect} />
          <PortalCountsPanel prospect={prospect} canEdit={perms.review} />
          <EnrichmentPanel
            prospect={prospect}
            canReview={perms.review}
            onAdd={() => setDialog('enrichment')}
          />
          <TimelinePanel prospect={prospect} />
        </div>
        <div className="flex flex-col gap-5">
          <TasksPanel prospect={prospect} canWork={perms.work} />
          <NotesPanel prospect={prospect} canWork={perms.work} />
          <RegionPanel prospect={prospect} />
        </div>
      </div>
      <EventDialog prospect={prospect} open={dialog === 'event'} onClose={() => setDialog(null)} />
      <TaskDialog prospect={prospect} open={dialog === 'task'} onClose={() => setDialog(null)} />
      <QuadrantDialog
        prospect={prospect}
        open={dialog === 'quadrant'}
        onClose={() => setDialog(null)}
      />
      <SuppressDialog
        prospect={prospect}
        open={dialog === 'suppress'}
        onClose={() => setDialog(null)}
      />
      <EnrichmentDialog
        prospect={prospect}
        open={dialog === 'enrichment'}
        onClose={() => setDialog(null)}
      />
    </div>
  );
}

// ------------------------------------------------------------------ CRECI from websites

/** CRECI-SP's public search: a person checks the number there (it has a CAPTCHA, by design). */
const CRECI_SP_SEARCH = 'https://www.crecisp.gov.br/cidadao/buscaporcorretores';

type CreciCandidate = {
  found: boolean;
  reachable?: boolean;
  number: string;
  url: string;
  snippet: string;
};

/** "28115-J" -> "CRECI-SP 28.115-J" */
function formatCreciNumber(number: string): string {
  const [digits = '', letter = ''] = number.split('-');
  return `CRECI-SP ${Number(digits).toLocaleString('pt-BR')}-${letter}`;
}

// ------------------------------------------------------------------ header

function Banners({ prospect, canReview }: { prospect: Prospect; canReview: boolean }) {
  const t = useTranslations('backoffice.prospecting.prospect.banners');
  const tFields = useTranslations('backoffice.prospecting.prospect.enrichment.fields');
  const tEnrichment = useTranslations('backoffice.prospecting.prospect.enrichment');
  const review = useReviewEnrichment();
  const pending = prospect.enrichment.find((r) => r.needs_review);
  return (
    <>
      {prospect.suppressed_at ? (
        <Callout tone="risk">
          {t('suppressed', {
            date: formatDate(new Date(prospect.suppressed_at)),
            reason: prospect.suppression_reason ?? '',
          })}
        </Callout>
      ) : null}
      {prospect.converted_at ? (
        <Callout tone="info">
          {t('converted', { date: formatDate(new Date(prospect.converted_at)) })}{' '}
          <Link href="/creci" className="font-semibold underline">
            {t('convertedCreci')}
          </Link>
        </Callout>
      ) : null}
      {prospect.holdout ? <Callout tone="info">{t('holdout')}</Callout> : null}
      {prospect.score?.insufficient && !prospect.quadrant ? (
        <Callout tone="attention">{t('insufficient')}</Callout>
      ) : null}
      {pending ? (
        <Callout tone="attention">
          {t('review', {
            source: pending.source_label ?? pending.source,
            value: `${tFields(pending.field)}: ${
              pending.field === 'creci_candidate'
                ? formatCreciNumber((pending.value as CreciCandidate).number)
                : String(pending.value)
            }`,
            confidence: formatConfidence(pending.confidence),
          })}
          {canReview ? (
            <span className="ml-2 inline-flex gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={review.isPending}
                onClick={() =>
                  review.mutate({ id: prospect.id, recordId: pending.id, decision: 'confirmed' })
                }
              >
                {tEnrichment('confirm')}
              </Button>
            </span>
          ) : null}
        </Callout>
      ) : null}
    </>
  );
}

function ContactValue({
  prospect,
  point,
  canReveal,
}: {
  prospect: Prospect;
  point: Prospect['contact_points'][number];
  canReveal: boolean;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.reveal');
  const tc = useTranslations('backoffice.prospecting.common');
  const sensitive = useSensitive();
  const [value, setValue] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex items-center gap-2">
      <span className="font-mono">{value ?? point.masked}</span>
      {canReveal && value === null ? (
        <Button
          variant="ghost"
          size="sm"
          aria-label={t('label', { channel: tc(`channels.${point.channel}`), name: prospect.name })}
          onClick={() => setOpen(true)}
        >
          {t('button')}
        </Button>
      ) : null}
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t('title')}
        description={t('reasonHelp')}
        closeLabel={tc('close')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              {tc('cancel')}
            </Button>
            <Button
              disabled={reason.trim().length < 5}
              onClick={async () => {
                setError(null);
                try {
                  const out = await sensitive(() =>
                    revealProspectContact(prospect.id, point.id, reason.trim()),
                  );
                  setValue(out.value);
                  setOpen(false);
                } catch (e) {
                  if (!isReauthCancelled(e)) setError(tc('error'));
                }
              }}
            >
              {t('confirm')}
            </Button>
          </>
        }
      >
        <Textarea label={t('reason')} value={reason} onChange={(e) => setReason(e.target.value)} />
        {error ? (
          <p role="alert" className="mt-2 type-caption text-danger">
            {error}
          </p>
        ) : null}
      </Dialog>
    </span>
  );
}

function ConsentLine({ prospect }: { prospect: Prospect }) {
  const t = useTranslations('backoffice.prospecting.prospect.consent');
  const parts = prospect.consents.map((c) => {
    const date = (iso: string | null | undefined) => (iso ? formatDate(new Date(iso)) : '');
    if (c.channel === 'whatsapp') {
      if (c.status === 'granted') return t('whatsapp.granted', { date: date(c.granted_at) });
      if (c.status === 'revoked') return t('whatsapp.revoked', { date: date(c.revoked_at) });
      return t('whatsapp.none');
    }
    if (c.status === 'revoked') return t('email.revoked', { date: date(c.revoked_at) });
    if (c.status === 'granted')
      return c.basis === 'opt_in'
        ? t('email.optIn', { date: date(c.granted_at) })
        : t('email.granted');
    return t('email.none');
  });
  return <p className="type-caption text-fg-muted">{parts.join(' · ')}</p>;
}

function Header({
  prospect,
  perms,
  closed,
  meId,
  onDialog,
}: {
  prospect: Prospect;
  perms: Record<'work' | 'manage' | 'review' | 'reveal' | 'admin', boolean>;
  closed: boolean;
  meId: string | null;
  onDialog: (d: Dialogs) => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect');
  const tc = useTranslations('backoffice.prospecting.common');
  const assign = useAssignProspects();
  const rescore = useRescoreProspect();
  return (
    <Panel>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="type-display-l">{prospect.name}</h2>
            <CreciBadge creci={prospect.creci} />
            <span className="rounded-control bg-ink-100 px-1.5 type-caption text-ink-700">
              {tc(`kinds.${prospect.kind}`)}
            </span>
            <Quadrant quadrant={prospect.quadrant} />
            <span className="rounded-pill bg-ink-100 px-2 py-0.5 type-caption font-semibold text-ink-700">
              {tc(`statuses.${prospect.status}`)}
            </span>
            {prospect.is_demo ? <Badge variant="demo">{tc('demo')}</Badge> : null}
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 type-body-s">
            <Phone aria-hidden className="size-4 text-fg-muted" />
            {prospect.contact_points.map((point) => (
              <ContactValue
                key={point.id}
                prospect={prospect}
                point={point}
                canReveal={perms.reveal}
              />
            ))}
            <span className="inline-flex items-center gap-2">
              <span className="text-fg-muted">{t('owner')}</span>
              {prospect.owner ? (
                <>
                  <span className="inline-flex size-7 items-center justify-center rounded-full bg-ink-100 type-caption font-semibold">
                    {initials(prospect.owner.name)}
                  </span>
                  {prospect.owner.name}
                </>
              ) : (
                t('noOwner')
              )}
            </span>
          </div>
          <ConsentLine prospect={prospect} />
          {prospect.agency ? (
            <p className="type-caption">
              <Link
                href={`/prospeccao/${prospect.agency.id}`}
                className="underline-offset-4 hover:underline"
              >
                {t('agency', { name: prospect.agency.name })}
              </Link>
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          {perms.work ? (
            <>
              <Button variant="secondary" onClick={() => onDialog('event')}>
                {t('actions.logEvent')}
              </Button>
              <Button variant="secondary" onClick={() => onDialog('task')}>
                {t('actions.createTask')}
              </Button>
            </>
          ) : null}
          {perms.manage || perms.admin ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="secondary" aria-label={t('actions.more')}>
                  <MoreHorizontal aria-hidden className="size-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                {perms.manage && meId ? (
                  <DropdownMenuItem
                    onSelect={() => assign.mutate({ ids: [prospect.id], ownerId: meId })}
                  >
                    {t('actions.assignMe')}
                  </DropdownMenuItem>
                ) : null}
                {perms.manage ? (
                  <DropdownMenuItem onSelect={() => onDialog('quadrant')}>
                    {t('actions.quadrant')}
                  </DropdownMenuItem>
                ) : null}
                {perms.manage && !closed ? (
                  <DropdownMenuItem onSelect={() => onDialog('suppress')}>
                    {t('actions.suppress')}
                  </DropdownMenuItem>
                ) : null}
                {perms.admin ? (
                  <DropdownMenuItem onSelect={() => rescore.mutate(prospect.id)}>
                    {t('actions.rescore')}
                  </DropdownMenuItem>
                ) : null}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </div>
      </div>
      {rescore.isSuccess ? (
        <p role="status" className="mt-2 type-caption text-success">
          {t('actions.rescored')}
        </p>
      ) : null}
    </Panel>
  );
}

// ------------------------------------------------------------------ score

function measured(
  key: string,
  value: unknown,
  t: ReturnType<typeof useTranslations<'backoffice.prospecting.prospect.score'>>,
): ReactNode {
  if (value === null || value === undefined)
    return <span className="text-fg-muted">{t('measured.none')}</span>;
  switch (key) {
    case 'inventory':
      return t('measured.inventory', { count: Number(value) });
    case 'neighborhood_fit':
      return Array.isArray(value) && value.length ? value.join(', ') : '—';
    case 'segment_fit':
      return t('measured.median', { value: formatBRL(Number(value)) });
    case 'scale': {
      const v = value as { kind: string; team_size?: number | null; linked?: boolean };
      if (v.kind === 'pj')
        return v.team_size && v.team_size > 1
          ? t('measured.pjTeam', { count: v.team_size })
          : t('measured.pj');
      return v.linked ? t('measured.pfTeam') : t('measured.pf');
    }
    case 'velocity':
      return t('measured.new', { count: Number(value) });
    case 'uniqueness':
      return t('measured.exclusive', { pct: formatShare(Number(value)) });
    default:
      return String(value);
  }
}

const one = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function ScorePanel({ prospect }: { prospect: Prospect }) {
  const t = useTranslations('backoffice.prospecting.prospect.score');
  const tE1 = useTranslations('backoffice.prospecting.prospect.timeline.types');
  const score = prospect.score;
  if (!score) {
    return (
      <Panel title={t('title')}>
        <p className="type-body-s text-fg-muted">{t('none')}</p>
      </Panel>
    );
  }
  const components = score.p_components as Record<
    string,
    { weight: number; percentile: number | null; points: number | null; value: unknown }
  >;
  const inputs = score.e0_inputs as Record<string, number | null>;
  const show = (v: number | null | undefined) =>
    v === null || v === undefined ? '—' : String(Math.round(v));
  const e0pct = formatShare(1 - score.blend_alpha);
  const e1pct = formatShare(score.blend_alpha);
  return (
    <Panel
      title={t('title')}
      aside={
        <span className="font-mono type-caption text-fg-muted">
          {t('model', { version: score.model_version, when: formatDayTime(score.scored_at) })}
        </span>
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-4">
          <Score
            p={score.p}
            e={score.e}
            coverage={score.coverage}
            quadrant={prospect.quadrant}
            size="md"
          />
          <span className="font-mono type-caption">{formatPriority(score.priority)}</span>
        </div>
        <div className="flex flex-col gap-6">
          <section className="flex flex-col gap-2">
            <h3 className="type-body-s font-semibold">{t('p')}</h3>
            <ScoreBreakdownTable
              caption={t('p')}
              headers={{
                component: t('headers.component'),
                weight: t('headers.weight'),
                measured: t('headers.measured'),
                percentile: t('headers.percentile'),
                points: t('headers.points'),
              }}
              rows={P_ORDER.filter((key) => components[key])
                .map((key) => [key, components[key]!] as const)
                .map(([key, c]) => ({
                  key,
                  component: t(`components.${key}`),
                  weight: String(Math.round(c.weight * 100)),
                  measured: measured(key, c.value, t),
                  percentile: c.percentile === null ? '—' : String(Math.round(c.percentile)),
                  points: c.points === null ? '—' : one.format(c.points),
                }))}
              totalLabel={t('total')}
              total={String(Math.round(score.p))}
            />
            <p className="type-caption text-fg-muted">
              {t('coverage', { pct: formatShare(score.coverage) })}
            </p>
          </section>
          <section className="flex flex-col gap-2">
            <h3 className="type-body-s font-semibold">{t('e')}</h3>
            <p className="type-caption">
              <strong>{t('e0', { value: Math.round(score.e0) })}</strong> (
              {t('e0Inputs', {
                digital: show(inputs.digital_activity),
                reach: show(inputs.reachability),
                open: show(inputs.channel_openness),
                career: show(inputs.career_stage),
                warm: show(inputs.warm_path),
              })}
              )
            </p>
            {score.e1_events.length ? (
              <div className="overflow-x-auto rounded-card border border-line">
                <table className="w-full border-collapse type-body-s">
                  <caption className="sr-only">{t('e1Headers.event')}</caption>
                  <thead className="bg-subtle text-left type-caption font-semibold">
                    <tr>
                      {(['event', 'when', 'points', 'decayed'] as const).map((h) => (
                        <th
                          key={h}
                          scope="col"
                          className={`px-3 py-2 ${h === 'points' || h === 'decayed' ? 'text-right' : ''}`}
                        >
                          {t(`e1Headers.${h}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {score.e1_events.map((row) => (
                      <tr
                        key={`${String(row.type)}-${String(row.at)}`}
                        className="border-t border-line"
                      >
                        <th scope="row" className="px-3 py-2 text-left font-normal">
                          {tE1(String(row.type))}
                        </th>
                        <td className="px-3 py-2 font-mono">
                          {formatDayTime(String(row.at)).split(' ')[0]}
                        </td>
                        <td className="px-3 py-2 text-right font-mono">+{String(row.points)}</td>
                        <td className="px-3 py-2 text-right font-mono">
                          {one.format(Number(row.decayed))}
                        </td>
                      </tr>
                    ))}
                    <tr className="border-t-2 border-ink-900 font-semibold">
                      <th scope="row" colSpan={3} className="px-3 py-2 text-left">
                        {t('e1Total')}
                      </th>
                      <td className="px-3 py-2 text-right font-mono">{Math.round(score.e1)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="type-caption text-fg-muted">{t('e1None')}</p>
            )}
            <p className="rounded-control bg-subtle px-3 py-2 font-mono type-caption">
              {score.touches
                ? t('blend', { e0pct, e1pct, touches: score.touches, e: Math.round(score.e) })
                : t('e0Only', { e0: Math.round(score.e0) })}
            </p>
          </section>
        </div>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------ portal counts

function PortalCountsPanel({ prospect, canEdit }: { prospect: Prospect; canEdit: boolean }) {
  const t = useTranslations('backoffice.prospecting.prospect.portals');
  const add = useAddEnrichment();
  const rescore = useRescoreProspect();
  const saved = latestCounts(prospect.enrichment);
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);
  const entries = PORTALS.flatMap((portal) => {
    const raw = counts[portal.key] ?? '';
    return raw.trim() ? [{ portal, raw, count: parseCount(raw) }] : [];
  });
  const invalid = entries.some((e) => e.count === null);
  const pending = add.isPending || rescore.isPending;
  const save = async () => {
    setDone(false);
    for (const { portal, count } of entries) {
      if (count === null) continue;
      await add.mutateAsync({
        id: prospect.id,
        field: 'active_listings',
        value: count,
        sourceLabel: portalSourceLabel(portal),
      });
    }
    await rescore.mutateAsync(prospect.id);
    setCounts({});
    setDone(true);
  };
  return (
    <Panel title={t('title')}>
      <p className="type-body-s text-fg-muted">{t('help')}</p>
      <form
        aria-label={t('title')}
        className="mt-3 flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (entries.length && !invalid) void save().catch(() => undefined);
        }}
      >
        <ul className="flex flex-col gap-3">
          {PORTALS.map((portal) => {
            const last = saved[portal.key];
            const raw = counts[portal.key] ?? '';
            return (
              <li key={portal.key} className="flex flex-wrap items-end gap-3">
                <div className="flex min-w-40 flex-col gap-0.5">
                  <span className="type-body-s font-semibold">{portal.name}</span>
                  <a
                    href={portalSearchUrl(portal, prospect.name, prospect.creci)}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="type-caption font-semibold underline"
                  >
                    {t('search', { portal: portal.name })}
                  </a>
                  <span className="type-caption text-fg-muted">
                    {last
                      ? t('last', {
                          count: formatNumber(last.count),
                          date: formatDayTime(last.collectedAt).split(' ')[0] ?? '',
                        })
                      : t('never')}
                  </span>
                </div>
                {canEdit ? (
                  <Input
                    label={t('count', { portal: portal.name })}
                    inputMode="numeric"
                    value={raw}
                    onChange={(e) => {
                      setDone(false);
                      setCounts((c) => ({ ...c, [portal.key]: e.target.value }));
                    }}
                    error={raw.trim() && parseCount(raw) === null ? t('invalid') : undefined}
                    className="w-32"
                  />
                ) : null}
              </li>
            );
          })}
        </ul>
        {canEdit ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" size="sm" disabled={!entries.length || invalid || pending}>
              {pending ? t('saving') : t('save')}
            </Button>
            {done ? (
              <span role="status" className="type-caption text-fg-muted">
                {t('saved')}
              </span>
            ) : null}
            {add.isError || rescore.isError ? (
              <span role="alert" className="type-caption text-danger">
                {t('error')}
              </span>
            ) : null}
          </div>
        ) : null}
      </form>
    </Panel>
  );
}

// ------------------------------------------------------------------ enrichment

function EnrichmentPanel({
  prospect,
  canReview,
  onAdd,
}: {
  prospect: Prospect;
  canReview: boolean;
  onAdd: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.enrichment');
  const review = useReviewEnrichment();
  const value = (field: string, v: unknown): ReactNode => {
    if (field === 'creci_candidate' && v && typeof v === 'object') {
      const c = v as CreciCandidate;
      if (!c.found) return c.reachable === false ? t('siteUnreachable') : t('creciNotOnSite');
      return (
        <span className="flex flex-col gap-0.5">
          <span className="type-code">{formatCreciNumber(c.number)}</span>
          <span className="type-caption text-fg-muted">“{c.snippet}”</span>
          <a
            href={c.url}
            target="_blank"
            rel="noreferrer noopener"
            className="type-caption font-semibold underline"
          >
            {t('openPage')}
          </a>
        </span>
      );
    }
    if (v && typeof v === 'object' && 'found' in v) {
      const obj = v as { found: boolean; legal_name?: string; status?: string };
      if (!obj.found) return t('notFound');
      if (field === 'google_business_profile') return t('placeId');
      return t('companyValue', { name: obj.legal_name ?? '', status: obj.status ?? '' });
    }
    if (field === 'creci_status' && v && typeof v === 'object') {
      return t(`creciStatuses.${(v as { status: 'active' }).status}`);
    }
    if (field === 'median_price_cents') return formatBRL(Number(v));
    if (field === 'exclusive_share') return formatShare(Number(v));
    if (typeof v === 'boolean') return v ? t('yes') : t('no');
    if (typeof v === 'number') return formatNumber(v);
    return String(v);
  };
  return (
    <Panel
      title={t('title')}
      aside={
        canReview ? (
          <Button variant="secondary" size="sm" onClick={onAdd}>
            {t('add')}
          </Button>
        ) : null
      }
    >
      {prospect.enrichment.length === 0 ? (
        <p className="type-body-s text-fg-muted">{t('empty')}</p>
      ) : (
        <EnrichmentSourceTable
          caption={t('caption')}
          headers={{
            source: t('headers.source'),
            field: t('headers.field'),
            value: t('headers.value'),
            confidence: t('headers.confidence'),
            collectedAt: t('headers.collectedAt'),
          }}
          rows={prospect.enrichment.map((r) => {
            const found = !(
              r.value &&
              typeof r.value === 'object' &&
              'found' in r.value &&
              !(r.value as { found: boolean }).found
            );
            return {
              key: r.id,
              source: r.source_label ?? r.source,
              field: t(`fields.${r.field}`),
              value:
                r.review_status === 'rejected' ? (
                  <s>{value(r.field, r.value)}</s>
                ) : (
                  value(r.field, r.value)
                ),
              confidence: found ? formatConfidence(r.confidence) : '—',
              low: r.needs_review,
              collectedAt: formatDayTime(r.collected_at).split(' ')[0] ?? '',
              actions:
                r.needs_review && canReview ? (
                  <span className="flex flex-wrap gap-2">
                    {r.field === 'creci_candidate' ? (
                      <a
                        href={CRECI_SP_SEARCH}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="type-caption font-semibold underline"
                      >
                        {t('checkOnCreci')}
                      </a>
                    ) : null}
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={review.isPending}
                      onClick={() =>
                        review.mutate({ id: prospect.id, recordId: r.id, decision: 'confirmed' })
                      }
                    >
                      {r.field === 'creci_candidate' ? t('confirmCreci') : t('confirm')}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={review.isPending}
                      onClick={() =>
                        review.mutate({ id: prospect.id, recordId: r.id, decision: 'rejected' })
                      }
                    >
                      {t('reject')}
                    </Button>
                  </span>
                ) : r.review_status === 'rejected' ? (
                  <span className="type-caption text-fg-muted">{t('rejected')}</span>
                ) : undefined,
            };
          })}
        />
      )}
    </Panel>
  );
}

// ------------------------------------------------------------------ timeline

function actorKind(type: string): ActorKind {
  return type === 'claude_mcp' || type === 'automation' || type === 'model' ? type : 'staff';
}

function TimelinePanel({ prospect }: { prospect: Prospect }) {
  const t = useTranslations('backoffice.prospecting.prospect.timeline');
  const tc = useTranslations('backoffice.prospecting.common');
  const [view, setView] = useState<'all' | 'messages' | 'events'>('all');
  const items = prospect.timeline.filter((e) =>
    view === 'all'
      ? true
      : view === 'messages'
        ? MESSAGE_TYPES.has(e.type)
        : !MESSAGE_TYPES.has(e.type),
  );
  const text = (e: Prospect['timeline'][number]) => {
    const p = e.payload as Record<string, unknown>;
    return t(`types.${e.type}`, {
      source: String(p.source ?? ''),
      title: String(p.title ?? ''),
      count: Array.isArray(p.sources) ? p.sources.length : 0,
      p: String(p.p ?? ''),
      e: String(p.e ?? ''),
      quadrant: p.quadrant ? tc(`quadrants.${String(p.quadrant)}`) : tc('quadrants.none'),
    });
  };
  return (
    <Panel
      title={t('title')}
      aside={
        <SegmentedControl
          label={t('title')}
          size="sm"
          value={view}
          onValueChange={(v) => setView(v as typeof view)}
          options={(['all', 'messages', 'events'] as const).map((v) => ({
            value: v,
            label: t(`filters.${v}`),
          }))}
        />
      }
    >
      {items.length === 0 ? (
        <p className="type-body-s text-fg-muted">{t('empty')}</p>
      ) : (
        <ol className="flex flex-col">
          {items.map((e) => {
            const note = (e.payload as { note?: string | null }).note;
            return (
              <li
                key={e.id}
                className="grid grid-cols-[7rem_1fr] gap-4 border-t border-line py-3 first:border-t-0"
              >
                <span className="font-mono type-caption text-fg-muted">
                  {formatDayTime(e.created_at)}
                </span>
                <div className="flex flex-col gap-1">
                  <p className="type-body-s">
                    {text(e)}
                    {e.channel ? (
                      <span className="text-fg-muted"> · {tc(`channels.${e.channel}`)}</span>
                    ) : null}
                  </p>
                  {note ? <p className="type-caption text-fg-muted">{note}</p> : null}
                  <ActorBadge
                    kind={actorKind(e.actor_type)}
                    label={
                      e.actor_type === 'staff'
                        ? (e.actor_name ?? tc('actors.staff'))
                        : tc(`actors.${e.actor_type}`)
                    }
                    person={e.actor_name}
                  />
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </Panel>
  );
}

// ------------------------------------------------------------------ side column

function TasksPanel({ prospect, canWork }: { prospect: Prospect; canWork: boolean }) {
  const t = useTranslations('backoffice.prospecting.prospect.tasks');
  const complete = useCompleteProspectTask();
  const open = prospect.tasks.filter((x) => !x.completed_at);
  return (
    <Panel title={t('title')} id="tarefas">
      {open.length === 0 ? (
        <p className="type-body-s text-fg-muted">{t('empty')}</p>
      ) : (
        <ul className="flex flex-col">
          {open.map((task) => (
            <li
              key={task.id}
              className="flex items-center justify-between gap-3 border-t border-line py-2.5 first:border-t-0"
            >
              <span className="type-body-s">{task.title}</span>
              <span className="flex items-center gap-2">
                <span className="font-mono type-caption">
                  {task.due_at ? formatDayTime(task.due_at) : ''}
                </span>
                {canWork ? (
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={t('complete', { title: task.title })}
                    disabled={complete.isPending}
                    onClick={() => complete.mutate(task.id)}
                  >
                    {t('done')}
                  </Button>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function NotesPanel({ prospect, canWork }: { prospect: Prospect; canWork: boolean }) {
  const t = useTranslations('backoffice.prospecting.prospect.notes');
  const add = useAddProspectNote();
  const [body, setBody] = useState('');
  return (
    <Panel title={t('title')}>
      <div className="flex flex-col gap-3">
        {canWork ? (
          <form
            className="flex flex-col gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (!body.trim()) return;
              add.mutate({ id: prospect.id, body: body.trim() }, { onSuccess: () => setBody('') });
            }}
          >
            <Textarea
              label={<span className="sr-only">{t('label')}</span>}
              placeholder={t('placeholder')}
              value={body}
              onChange={(e) => setBody(e.target.value)}
            />
            <Button
              type="submit"
              variant="secondary"
              size="sm"
              disabled={!body.trim() || add.isPending}
              className="self-end"
            >
              {t('save')}
            </Button>
          </form>
        ) : null}
        {prospect.notes.length === 0 ? (
          <p className="type-caption text-fg-muted">{t('empty')}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {prospect.notes.map((n) => (
              <li
                key={n.id}
                className="flex flex-col gap-1 border-t border-line pt-2 first:border-t-0"
              >
                <p className="type-body-s whitespace-pre-line">{n.body}</p>
                <ActorBadge
                  kind={n.via_claude ? 'claude_mcp' : 'staff'}
                  label={n.via_claude ? 'via Claude' : (n.author_name ?? '')}
                  person={n.author_name}
                />
                <span className="font-mono type-caption text-fg-muted">
                  {formatDayTime(n.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  );
}

function RegionPanel({ prospect }: { prospect: Prospect }) {
  const t = useTranslations('backoffice.prospecting.prospect.region');
  return (
    <Panel title={t('title')}>
      {prospect.region.length === 0 ? (
        <p className="type-body-s text-fg-muted">{t('empty')}</p>
      ) : (
        <div className="overflow-x-auto rounded-card border border-line">
          <table className="w-full border-collapse type-body-s">
            <caption className="sr-only">{t('caption')}</caption>
            <thead className="bg-subtle text-left type-caption font-semibold">
              <tr>
                <th scope="col" className="px-3 py-2">
                  {t('headers.neighborhood')}
                </th>
                <th scope="col" className="px-3 py-2 text-right">
                  {t('headers.stock')}
                </th>
                <th scope="col" className="px-3 py-2 text-right">
                  {t('headers.searches')}
                </th>
              </tr>
            </thead>
            <tbody>
              {prospect.region.map((r) => (
                <tr key={r.neighborhood} className="border-t border-line">
                  <th scope="row" className="px-3 py-2 text-left font-normal">
                    {r.neighborhood}
                  </th>
                  <td className="px-3 py-2 text-right font-mono">{formatNumber(r.our_stock)}</td>
                  <td className="px-3 py-2 text-right type-caption text-fg-muted">
                    {r.searches_per_month === null || r.searches_per_month === undefined
                      ? t('searchesLater')
                      : formatNumber(r.searches_per_month)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

// ------------------------------------------------------------------ dialogs

function ActionDialog({
  open,
  onClose,
  title,
  description,
  submitLabel,
  disabled,
  pending,
  error,
  onSubmit,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  submitLabel: string;
  disabled: boolean;
  pending: boolean;
  error: boolean;
  onSubmit: () => void;
  children: ReactNode;
}) {
  const tc = useTranslations('backoffice.prospecting.common');
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      title={title}
      description={description}
      closeLabel={tc('close')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {tc('cancel')}
          </Button>
          <Button disabled={disabled || pending} onClick={onSubmit}>
            {pending ? tc('saving') : submitLabel}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {children}
        {error ? (
          <p role="alert" className="type-caption text-danger">
            {tc('error')}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}

function EventDialog({
  prospect,
  open,
  onClose,
}: {
  prospect: Prospect;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.event');
  const tc = useTranslations('backoffice.prospecting.common');
  const log = useLogProspectEvent();
  const [type, setType] = useState<LoggableEvent>('call_logged');
  const [channel, setChannel] = useState<string>('phone');
  const [note, setNote] = useState('');
  return (
    <ActionDialog
      open={open}
      onClose={onClose}
      title={t('title')}
      submitLabel={tc('save')}
      disabled={false}
      pending={log.isPending}
      error={log.isError}
      onSubmit={() =>
        log.mutate(
          {
            id: prospect.id,
            type,
            channel: channel === 'none' ? null : (channel as EventChannel),
            note,
          },
          {
            onSuccess: () => {
              setNote('');
              onClose();
            },
          },
        )
      }
    >
      <Select
        label={t('type')}
        value={type}
        onValueChange={(v) => setType(v as LoggableEvent)}
        options={EVENT_TYPES.map((v) => ({ value: v, label: t(`types.${v}`) }))}
      />
      <Select
        label={t('channel')}
        value={channel}
        onValueChange={setChannel}
        options={[
          { value: 'none', label: t('noChannel') },
          ...EVENT_CHANNELS.map((c) => ({ value: c, label: tc(`channels.${c}`) })),
        ]}
      />
      <Textarea
        label={t('note')}
        value={note}
        maxLength={500}
        onChange={(e) => setNote(e.target.value)}
      />
    </ActionDialog>
  );
}

function TaskDialog({
  prospect,
  open,
  onClose,
}: {
  prospect: Prospect;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.tasks');
  const create = useCreateProspectTask();
  const [title, setTitle] = useState('');
  const [due, setDue] = useState('');
  return (
    <ActionDialog
      open={open}
      onClose={onClose}
      title={t('new')}
      submitLabel={t('create')}
      disabled={title.trim().length < 2}
      pending={create.isPending}
      error={create.isError}
      onSubmit={() =>
        create.mutate(
          { id: prospect.id, title: title.trim(), dueAt: due ? new Date(due).toISOString() : null },
          {
            onSuccess: () => {
              setTitle('');
              setDue('');
              onClose();
            },
          },
        )
      }
    >
      <Input
        label={t('titleField')}
        value={title}
        maxLength={200}
        onChange={(e) => setTitle(e.target.value)}
      />
      <Input
        label={t('due')}
        type="datetime-local"
        value={due}
        onChange={(e) => setDue(e.target.value)}
      />
    </ActionDialog>
  );
}

function QuadrantDialog({
  prospect,
  open,
  onClose,
}: {
  prospect: Prospect;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.quadrant');
  const tq = useTranslations('backoffice.prospecting.common.quadrants');
  const setQuadrant = useSetQuadrant();
  const [value, setValue] = useState<string>(prospect.quadrant_override ?? 'auto');
  const [reason, setReason] = useState('');
  return (
    <ActionDialog
      open={open}
      onClose={onClose}
      title={t('title')}
      description={t('help')}
      submitLabel={t('title')}
      disabled={reason.trim().length < 5}
      pending={setQuadrant.isPending}
      error={setQuadrant.isError}
      onSubmit={() =>
        setQuadrant.mutate(
          {
            id: prospect.id,
            quadrant: value === 'auto' ? null : (value as QuadrantKey),
            reason: reason.trim(),
          },
          {
            onSuccess: () => {
              setReason('');
              onClose();
            },
          },
        )
      }
    >
      <Select
        label={t('label')}
        value={value}
        onValueChange={setValue}
        options={[
          { value: 'auto', label: t('auto') },
          ...QUADRANTS.map((q) => ({ value: q, label: tq(q) })),
        ]}
      />
      <Textarea label={t('reason')} value={reason} onChange={(e) => setReason(e.target.value)} />
    </ActionDialog>
  );
}

function SuppressDialog({
  prospect,
  open,
  onClose,
}: {
  prospect: Prospect;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.suppress');
  const tc = useTranslations('backoffice.prospecting.common');
  const suppress = useSuppressProspect();
  const [scope, setScope] = useState<'all' | 'channel'>('all');
  const [channel, setChannel] = useState<'email' | 'whatsapp' | 'phone'>('email');
  const [reason, setReason] = useState('');
  return (
    <ActionDialog
      open={open}
      onClose={onClose}
      title={t('title')}
      description={t('help')}
      submitLabel={t('title')}
      disabled={reason.trim().length < 5}
      pending={suppress.isPending}
      error={suppress.isError}
      onSubmit={() =>
        suppress.mutate(
          {
            id: prospect.id,
            scope,
            channel: scope === 'channel' ? channel : null,
            reason: reason.trim(),
          },
          {
            onSuccess: () => {
              setReason('');
              onClose();
            },
          },
        )
      }
    >
      <SegmentedControl
        label={t('scope')}
        value={scope}
        onValueChange={(v) => setScope(v as 'all' | 'channel')}
        options={[
          { value: 'all', label: t('all') },
          { value: 'channel', label: t('channel') },
        ]}
      />
      {scope === 'channel' ? (
        <Select
          label={t('channel_label')}
          value={channel}
          onValueChange={(v) => setChannel(v as typeof channel)}
          options={(['email', 'whatsapp', 'phone'] as const).map((c) => ({
            value: c,
            label: tc(`channels.${c}`),
          }))}
        />
      ) : null}
      <Textarea label={t('reason')} value={reason} onChange={(e) => setReason(e.target.value)} />
    </ActionDialog>
  );
}

function EnrichmentDialog({
  prospect,
  open,
  onClose,
}: {
  prospect: Prospect;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.prospect.enrichment');
  const add = useAddEnrichment();
  const [field, setField] = useState<ManualField>('active_listings');
  const [value, setValue] = useState('');
  const [source, setSource] = useState('');
  const parse = (): number | string | boolean | Record<string, unknown> | null => {
    const raw = value.trim();
    if (field === 'warm_path') return raw === 'yes';
    if (field === 'creci_status') return raw ? { status: raw } : null;
    if (field === 'website' || field === 'linkedin' || field === 'creci_number') return raw || null;
    if (field === 'exclusive_share') {
      const n = Number(raw.replace('%', '').replace(',', '.'));
      return Number.isFinite(n) ? n / 100 : null;
    }
    if (field === 'median_price_cents') {
      const n = Number(raw.replace(/\./g, '').replace(',', '.'));
      return Number.isFinite(n) ? Math.round(n * 100) : null;
    }
    const n = Number(raw.replace(/\./g, ''));
    return Number.isInteger(n) && n >= 0 ? n : null;
  };
  const parsed = parse();
  return (
    <ActionDialog
      open={open}
      onClose={onClose}
      title={t('addTitle')}
      submitLabel={t('add')}
      disabled={parsed === null || source.trim().length < 2}
      pending={add.isPending}
      error={add.isError}
      onSubmit={() =>
        parsed !== null &&
        add.mutate(
          { id: prospect.id, field, value: parsed, sourceLabel: source.trim() },
          {
            onSuccess: () => {
              setValue('');
              onClose();
            },
          },
        )
      }
    >
      <Select
        label={t('field')}
        value={field}
        onValueChange={(v) => {
          setField(v as ManualField);
          setValue('');
        }}
        options={MANUAL_FIELDS.map((f) => ({ value: f, label: t(`fields.${f}`) }))}
      />
      {field === 'creci_status' ? (
        <Select
          label={t('value')}
          value={value || 'active'}
          onValueChange={setValue}
          options={(['active', 'inactive', 'suspended', 'cancelled'] as const).map((s) => ({
            value: s,
            label: t(`creciStatuses.${s}`),
          }))}
        />
      ) : field === 'warm_path' ? (
        <Select
          label={t('value')}
          value={value || 'no'}
          onValueChange={setValue}
          options={[
            { value: 'yes', label: t('yes') },
            { value: 'no', label: t('no') },
          ]}
        />
      ) : (
        <Input
          label={t('value')}
          value={value}
          placeholder={field === 'creci_number' ? t('creciNumberPlaceholder') : undefined}
          help={field === 'creci_number' ? t('creciNumberHint') : undefined}
          onChange={(e) => setValue(e.target.value)}
        />
      )}
      <Input
        label={t('source')}
        placeholder={t('sourcePlaceholder')}
        value={source}
        maxLength={80}
        onChange={(e) => setSource(e.target.value)}
      />
    </ActionDialog>
  );
}
