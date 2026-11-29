'use client';

import {
  Button,
  ErrorState,
  LoadingState,
  Panel,
  SourceBadge,
  StatusPill,
  Tabs,
  TabsList,
  TabsTrigger,
} from '@casvitta/ui';
import {
  BackofficePageHeader,
  Dialog,
  QueueTable,
  Textarea,
  type QueueColumn,
} from '@casvitta/ui/backoffice';
import { useRouter, useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useState } from 'react';

import { can, useStaffMe } from '@/lib/data/staff';
import {
  hostDocumentUrl,
  useDecideHostCheck,
  useStaffTravelHost,
  useStaffTravelHosts,
  type HostCheckKey,
  type HostTab,
  type StaffHostItem,
} from '@/lib/data/staff-travel';
import { formatDate, formatTime } from '@/lib/format';

import { formatToday } from './format';

const TABS: HostTab[] = ['in_review', 'verified', 'rejected', 'all'];
const TONE = { valid: 'success', in_review: 'info', pending: 'attention', invalid: 'danger', not_informed: 'neutral' } as const; // prettier-ignore
const isTab = (v: string | null): v is HostTab => TABS.includes(v as HostTab);

/**
 * Viagens › Anfitriões: host verification (no mockup; BO2's queue, detail and audit patterns,
 * DEVIATIONS.md). Documents open in a new tab and every opening is audited.
 */
export function TravelHostsScreen() {
  const t = useTranslations('backoffice.travelHosts');
  const tStates = useTranslations('backoffice.states');
  const router = useRouter();
  const params = useSearchParams();
  const tabParam = params.get('status');
  const tab: HostTab = isTab(tabParam) ? tabParam : 'in_review';
  const queue = useStaffTravelHosts(tab);
  const [selectedId, setSelectedId] = useState<string | null>(params.get('anfitriao'));
  const items = queue.data?.items ?? [];
  const selected = items.find((i) => i.id === selectedId) ?? items[0] ?? null;

  const primary: QueueColumn<StaffHostItem> = {
    key: 'name',
    header: t('columns.name'),
    cell: (i) => <span className="font-semibold text-fg">{i.display_name}</span>,
  };
  const columns: QueueColumn<StaffHostItem>[] = [
    {
      key: 'kind',
      header: t('columns.kind'),
      cell: (i) => <SourceBadge kind={i.source_kind}>{t(`kinds.${i.kind}`)}</SourceBadge>,
    },
    {
      key: 'waiting',
      header: t('columns.waiting'),
      cell: (i) => (i.waiting_hours === null ? '—' : t('hours', { hours: i.waiting_hours })),
    },
    {
      key: 'status',
      header: t('columns.status'),
      cell: (i) => (
        <StatusPill
          tone={
            i.verified ? 'success' : Object.values(i.checks).includes('invalid') ? 'danger' : 'info'
          }
        >
          {i.verified
            ? t('verified')
            : Object.values(i.checks).includes('invalid')
              ? t('rejected')
              : t('inReview')}
        </StatusPill>
      ),
    },
  ];

  return (
    <>
      <BackofficePageHeader
        date={formatToday()}
        title={t('title')}
        description={t('description')}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => (
          setSelectedId(null),
          router.replace(next === 'in_review' ? '/anfitrioes' : `/anfitrioes?status=${next}`)
        )}
      >
        <TabsList aria-label={t('title')} className="mb-5">
          {TABS.map((key) => (
            <TabsTrigger key={key} value={key} count={queue.data?.counts[key]}>
              {t(`tabs.${key}`)}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {queue.isPending ? (
        <LoadingState title={tStates('loading', { subject: t('subject') })} />
      ) : queue.isError ? (
        <ErrorState
          title={tStates('errorTitle', { subject: t('subject') })}
          stillWorks={tStates('errorStillWorks')}
          howToFix={tStates('errorHowToFix')}
          primaryAction={<Button onClick={() => queue.refetch()}>{tStates('retry')}</Button>}
        />
      ) : (
        <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_460px]">
          <QueueTable
            caption={t('title')}
            rows={items}
            primary={primary}
            rowKey={(i) => i.id}
            selectedKey={selected?.id ?? null}
            onSelect={(i) => setSelectedId(i.id)}
            selectLabel={(i) => t('select', { name: i.display_name })}
            columns={columns}
            empty={t(`empty.${tab}`)}
          />
          {selected ? <HostDetail key={selected.id} id={selected.id} /> : null}
        </div>
      )}
    </>
  );
}

function HostDetail({ id }: { id: string }) {
  const t = useTranslations('backoffice.travelHosts');
  const me = useStaffMe().data;
  const canVerify = Boolean(me && can(me, 'travel.hosts.verify'));
  const host = useStaffTravelHost(id);
  const decide = useDecideHostCheck(id);
  const [refusing, setRefusing] = useState<HostCheckKey | null>(null);
  const [reason, setReason] = useState('');
  const data = host.data;
  if (!data) return <LoadingState title={t('loading')} />;
  const rows: [string, string | null][] = [
    [t('fields.whatsapp'), data.whatsapp_e164],
    [t('fields.cnpj'), data.cnpj],
    [
      t('fields.cadastur'),
      data.cadastur_number
        ? `${data.cadastur_number}${data.cadastur_expires_on ? ` · ${t('until', { date: formatDate(new Date(`${data.cadastur_expires_on}T12:00:00-03:00`)) })}` : ''}`
        : null,
    ],
    [
      t('fields.creci'),
      data.creci
        ? `${data.creci}${data.creci_verified_at ? ` · ${t('creciVerified')}` : ''}`
        : null,
    ],
  ];
  return (
    <Panel className="flex flex-col gap-5" aria-label={data.display_name}>
      <header className="flex flex-col gap-1">
        <h2 className="type-title">{data.display_name}</h2>
        <p className="type-caption">
          {t(`kinds.${data.kind}`)}
          {data.submitted_at
            ? ` · ${t('submitted', { date: formatDate(new Date(data.submitted_at)) })}`
            : ''}
        </p>
      </header>
      <dl className="divide-y divide-line">
        {rows
          .filter(([, v]) => v)
          .map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4 py-2">
              <dt className="type-body-s text-fg-strong">{label}</dt>
              <dd className="text-right font-mono type-body-s">{value}</dd>
            </div>
          ))}
      </dl>
      {data.cnpj_lookup ? (
        <p className="rounded-control bg-subtle px-3 py-2 type-body-s">
          {data.cnpj_lookup.found
            ? t('receita', {
                name: data.cnpj_lookup.legal_name ?? '',
                status: data.cnpj_lookup.registration_status ?? '',
                city: `${data.cnpj_lookup.city ?? ''}/${data.cnpj_lookup.uf ?? ''}`,
              })
            : t('receitaMissing')}
        </p>
      ) : null}
      <section aria-labelledby="checks" className="flex flex-col gap-2">
        <h3 id="checks" className="type-body-s font-semibold">
          {t('checksTitle')}
        </h3>
        {data.required.length ? (
          <ul className="flex flex-col gap-2">
            {data.required.map((check) => (
              <li
                key={check}
                className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-3 py-2"
              >
                <span className="type-body-s">{t(`checks.${check}`)}</span>
                <span className="flex items-center gap-2">
                  <StatusPill tone={TONE[data.checks[check] ?? 'not_informed']}>
                    {t(`statuses.${data.checks[check] ?? 'not_informed'}`)}
                  </StatusPill>
                  {canVerify ? (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => decide.mutate({ check, status: 'valid' })}
                      >
                        {t('approve')}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => (setRefusing(check), setReason(''))}
                      >
                        {t('refuse')}
                      </Button>
                    </>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="type-body-s">{t('brokerNote')}</p>
        )}
        {data.review_reason ? (
          <p className="type-caption">{t('lastReason', { reason: data.review_reason })}</p>
        ) : null}
      </section>
      <section aria-labelledby="docs" className="flex flex-col gap-2">
        <h3 id="docs" className="type-body-s font-semibold">
          {t('documentsTitle')}
        </h3>
        {data.documents.length ? (
          <ul className="flex flex-col gap-1">
            {data.documents.map((d) => (
              <li key={d.id} className="flex items-center justify-between gap-3 type-body-s">
                <span>{t(`documents.${d.kind}`)}</span>
                {canVerify ? (
                  <a
                    href={hostDocumentUrl(data.id, d.id)}
                    target="_blank"
                    rel="noopener"
                    className="text-action underline"
                  >
                    {t('open', { name: d.filename })}
                  </a>
                ) : (
                  <span className="type-caption">{t('noAccess')}</span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="type-body-s text-fg-muted">{t('noDocuments')}</p>
        )}
        <p className="type-caption">{t('auditNote')}</p>
      </section>
      {data.stays.length ? (
        <section aria-labelledby="stays" className="flex flex-col gap-1">
          <h3 id="stays" className="type-body-s font-semibold">
            {t('staysTitle')}
          </h3>
          <ul className="flex flex-col gap-1 type-body-s">
            {data.stays.map((s) => (
              <li key={s.code}>
                <span className="font-mono">{s.code}</span> · {s.title}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {data.history.length ? (
        <section aria-labelledby="history" className="flex flex-col gap-1">
          <h3 id="history" className="type-body-s font-semibold">
            {t('historyTitle')}
          </h3>
          <ul className="flex flex-col gap-1 type-caption">
            {data.history.map((h, i) => (
              <li key={i}>
                {formatDate(new Date(h.occurred_at))} {formatTime(new Date(h.occurred_at))} ·{' '}
                {h.actor} ·{' '}
                {t(`actions.${h.action === 'travel_host.document_opened' ? 'opened' : 'decided'}`, {
                  check: String(h.details.check ?? h.details.kind ?? ''),
                  status: String(h.details.status ?? ''),
                })}
                {h.reason ? ` · “${h.reason}”` : ''}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <Dialog
        open={refusing !== null}
        onOpenChange={(open) => (open ? null : setRefusing(null))}
        title={t('refuseTitle')}
        closeLabel={t('cancel')}
        description={t('refuseHelp')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setRefusing(null)}>
              {t('cancel')}
            </Button>
            <Button
              variant="danger"
              disabled={reason.trim().length < 3}
              loading={decide.isPending}
              onClick={() => {
                if (refusing)
                  decide.mutate(
                    { check: refusing, status: 'invalid', reason: reason.trim() },
                    { onSuccess: () => setRefusing(null) },
                  );
              }}
            >
              {t('refuse')}
            </Button>
          </>
        }
      >
        <Textarea label={t('reason')} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Dialog>
    </Panel>
  );
}
