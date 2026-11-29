'use client';

import { Button, DataTable, EmptyState, StatusPill } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';

import { useHostStays } from '@/lib/data/travel-host';

import { HostFrame } from './HostFrame';

const TONE = { draft: 'neutral', published: 'success', paused: 'attention' } as const;

/** Viagens › Hospedagens: the host's stays, each opening its calendar and prices. */
export function HostStaysScreen() {
  const t = useTranslations('travel.host');
  const stays = useHostStays();
  const create = (
    <Button asChild size="sm">
      <Link href="/viagens/cadastro">{t('stays.create')}</Link>
    </Button>
  );
  return (
    <HostFrame
      title={t('title.stays')}
      lead={t('stays.lead')}
      actions={create}
      loading={stays.isLoading}
      error={stays.isError}
      onRetry={() => void stays.refetch()}
    >
      {stays.data?.length ? (
        <DataTable
          caption={t('stays.caption')}
          rows={stays.data}
          rowKey={(s) => s.code}
          columns={[
            {
              key: 'code',
              header: t('stays.code'),
              cell: (s) => (
                <Link
                  href={`/viagens/hospedagens/${s.code}`}
                  className="font-mono text-action underline"
                >
                  {s.code}
                </Link>
              ),
            },
            { key: 'title', header: t('stays.titleCol'), cell: (s) => s.title },
            {
              key: 'destination',
              header: t('stays.destination'),
              cell: (s) => `${s.destination.name}, ${s.destination.state}`,
            },
            {
              key: 'status',
              header: t('stays.status'),
              cell: (s) => (
                <StatusPill tone={TONE[s.status]}>{t(`stays.statuses.${s.status}`)}</StatusPill>
              ),
            },
            {
              key: 'open',
              header: t('stays.open'),
              numeric: true,
              cell: (s) => String(s.open_requests),
            },
          ]}
        />
      ) : stays.data ? (
        <EmptyState title={t('stays.empty')} actions={create} />
      ) : null}
    </HostFrame>
  );
}
