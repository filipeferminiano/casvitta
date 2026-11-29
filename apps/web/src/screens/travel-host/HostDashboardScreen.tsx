'use client';

import { Button, DataTable, EmptyState, StatTile, StatusPill } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';

import { useHost, useHostDashboard } from '@/lib/data/travel-host';
import { money } from '@/screens/travel/travel-format';

import { HostFrame, REQUEST_TONE, shortRange } from './HostFrame';

/** Viagens › Painel (VG11). Protected-booking blocks (share, payouts, reviews) are deferred. */
export function HostDashboardScreen() {
  const t = useTranslations('travel.host');
  const host = useHost();
  const board = useHostDashboard();
  if (host.data === null) {
    return (
      <HostFrame title={t('title.dashboard')}>
        <EmptyState
          title={t('dashboard.noHost')}
          actions={
            <Button asChild>
              <Link href="/viagens/cadastro">{t('dashboard.continue')}</Link>
            </Button>
          }
        />
      </HostFrame>
    );
  }
  const data = board.data;
  return (
    <HostFrame
      title={t('title.dashboard')}
      lead={data ? t('dashboard.lead', { count: data.published_count }) : undefined}
      demo={data?.upcoming.some((r) => r.is_demo)}
      loading={board.isLoading || host.isLoading}
      error={board.isError}
      onRetry={() => void board.refetch()}
      actions={
        <>
          <Button asChild variant="secondary" size="sm">
            <Link href="/viagens/hospedagens">{t('dashboard.calendar')}</Link>
          </Button>
          <Button asChild variant="secondary" size="sm">
            <Link href="/viagens/pedidos">{t('dashboard.requests')}</Link>
          </Button>
        </>
      }
    >
      {data ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile
              label={t('dashboard.occupancy')}
              value={data.occupancy_pct === null ? '—' : `${data.occupancy_pct}%`}
              caption={t('dashboard.occupancyCaption')}
              highlighted
            />
            <StatTile
              label={t('dashboard.average')}
              value={data.average_nightly_cents === null ? '—' : money(data.average_nightly_cents)}
              caption={t('dashboard.averageCaption')}
            />
            <StatTile
              label={t('dashboard.unanswered')}
              value={String(data.unanswered_count)}
              caption={t('dashboard.unansweredCaption')}
              attention={data.unanswered_count > 0}
            />
            <StatTile
              label={t('dashboard.response')}
              value={
                data.median_response_minutes === null
                  ? '—'
                  : t('dashboard.responseValue', { minutes: data.median_response_minutes })
              }
              caption={t('dashboard.responseCaption')}
            />
          </div>
          <section aria-labelledby="proximos" className="flex flex-col gap-3">
            <h2 id="proximos" className="type-title">
              {t('dashboard.upcoming')}
            </h2>
            {data.upcoming.length ? (
              <DataTable
                caption={t('dashboard.upcoming')}
                rows={data.upcoming}
                rowKey={(r) => r.code}
                columns={[
                  { key: 'who', header: t('requests.who'), cell: (r) => r.guest_name },
                  { key: 'stay', header: t('requests.stay'), cell: (r) => r.stay_title },
                  {
                    key: 'dates',
                    header: t('requests.dates'),
                    cell: (r) => (
                      <span className="font-mono tabular">{shortRange(r.checkin, r.checkout)}</span>
                    ),
                  },
                  {
                    key: 'total',
                    header: t('requests.total'),
                    numeric: true,
                    cell: (r) => (r.total_cents ? money(r.total_cents) : '—'),
                  },
                  {
                    key: 'status',
                    header: t('requests.status'),
                    cell: (r) => (
                      <StatusPill tone={REQUEST_TONE[r.status]}>
                        {t(`requests.statuses.${r.status}`)}
                      </StatusPill>
                    ),
                  },
                ]}
              />
            ) : (
              <EmptyState
                title={t('dashboard.empty')}
                actions={
                  <Button asChild variant="secondary">
                    <Link href="/viagens/hospedagens">{t('dashboard.createStay')}</Link>
                  </Button>
                }
              />
            )}
          </section>
        </>
      ) : null}
    </HostFrame>
  );
}
