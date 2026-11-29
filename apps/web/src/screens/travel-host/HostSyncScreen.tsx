'use client';

import { Button, Callout, Input, Panel, Select, StatusPill, useToast } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';

import { SITE_URL } from '@/config/site';
import { track } from '@/lib/analytics';
import {
  TravelHostError,
  useAddFeed,
  useDeleteFeed,
  useHostRequests,
  useHostStay,
  useSyncStay,
} from '@/lib/data/travel-host';
import { formatTime } from '@/lib/format';
import { fullDate } from '@/screens/travel/travel-format';

import { HostFrame } from './HostFrame';

const TONE = { pending: 'neutral', ok: 'success', error: 'danger' } as const;

/** Imóveis › CV-… › Temporada › Sincronizar (TB3): export link, imported calendars, conflicts. */
export function HostSyncScreen({ code }: { code: string }) {
  const t = useTranslations('travel.host');
  const stay = useHostStay(code);
  const requests = useHostRequests();
  const add = useAddFeed(code);
  const remove = useDeleteFeed(code);
  const sync = useSyncStay(code);
  const toast = useToast();
  const [platform, setPlatform] = useState<'airbnb' | 'booking' | 'other'>('airbnb');
  const exportUrl = stay.data ? `${SITE_URL}${stay.data.ical_export_path}` : '';
  const conflicts = (requests.data ?? []).filter(
    (r) => r.stay_code === code && r.status === 'conflict',
  );
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const url = String(new FormData(form).get('url') ?? '').trim();
    try {
      await add.mutateAsync({ platform, url });
      track({ name: 'connect_calendar', platform });
      form.reset();
    } catch (error) {
      toast({ tone: 'neutral', title: error instanceof TravelHostError ? error.message : '' });
    }
  };
  return (
    <HostFrame
      eyebrow={t('sync.crumbs', { code })}
      title={t('title.sync')}
      lead={t('sync.lead')}
      demo={stay.data?.is_demo}
      loading={stay.isLoading}
      error={stay.isError}
      onRetry={() => void stay.refetch()}
    >
      {stay.data ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="flex flex-col gap-6">
            {conflicts.map((r) => (
              <Callout key={r.code} tone="risk" title={t('sync.conflict')}>
                <p>
                  {t('sync.conflictText', {
                    platform: t(`sync.platforms.${(r.status_reason ?? 'other') as 'airbnb'}`),
                    code: r.code,
                    start: fullDate(r.checkin),
                    end: fullDate(r.checkout),
                  })}
                </p>
                <Link href="/viagens/pedidos" className="mt-1 inline-block text-action underline">
                  {t('sync.seeRequests')}
                </Link>
              </Callout>
            ))}
            <Panel className="flex flex-col gap-2">
              <h2 className="type-body font-semibold">{t('sync.export')}</h2>
              <p className="type-body-s text-fg-muted">{t('sync.exportHelp')}</p>
              <div className="flex flex-wrap items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-control bg-subtle px-3 py-2 font-mono type-code">
                  {exportUrl}
                </code>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    void navigator.clipboard.writeText(exportUrl);
                    toast({ tone: 'success', title: t('sync.copied') });
                  }}
                >
                  {t('sync.copy')}
                </Button>
              </div>
            </Panel>
            <section aria-labelledby="importados" className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 id="importados" className="type-title">
                  {t('sync.feeds')}
                </h2>
                {stay.data.feeds.length ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => sync.mutate()}
                    loading={sync.isPending}
                  >
                    {t('sync.syncNow')}
                  </Button>
                ) : null}
              </div>
              {stay.data.feeds.length ? (
                <ul className="flex flex-col gap-3">
                  {stay.data.feeds.map((f) => (
                    <li
                      key={f.id}
                      className="flex flex-col gap-1 rounded-card border border-line bg-panel p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <span className="type-body-s font-semibold">
                          {t(`sync.platforms.${f.platform}`)}
                        </span>
                        <StatusPill tone={TONE[f.status]}>
                          {t(`sync.status.${f.status}`)}
                        </StatusPill>
                      </div>
                      <code className="truncate font-mono type-code text-fg-muted">{f.url}</code>
                      {f.last_read_at ? (
                        <span className="type-caption">
                          {t('sync.lastRead', {
                            when: `${fullDate(f.last_read_at.slice(0, 10))} ${formatTime(new Date(f.last_read_at))}`,
                          })}
                        </span>
                      ) : null}
                      {f.status === 'error' && f.error ? (
                        <p className="type-body-s text-danger">
                          {t('sync.error', {
                            reason: f.error.startsWith('http_')
                              ? `HTTP ${f.error.slice(5)}`
                              : t(`sync.errors.${f.error as 'dns'}`),
                          })}
                        </p>
                      ) : null}
                      <div>
                        <Button variant="ghost" size="sm" onClick={() => remove.mutate(f.id)}>
                          {t('sync.remove')}
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="type-body-s text-fg-muted">{t('sync.empty')}</p>
              )}
              <form
                onSubmit={submit}
                className="grid items-end gap-3 md:grid-cols-[180px_minmax(0,1fr)_auto]"
              >
                <Select
                  label={t('onboarding.calendar.platform')}
                  value={platform}
                  onValueChange={(v) => setPlatform(v as typeof platform)}
                  options={(['airbnb', 'booking', 'other'] as const).map((p) => ({
                    value: p,
                    label: t(`sync.platforms.${p}`),
                  }))}
                />
                <Input
                  name="url"
                  type="url"
                  label={t('onboarding.calendar.url')}
                  placeholder="https://"
                  required
                />
                <Button type="submit" loading={add.isPending}>
                  {t('sync.add')}
                </Button>
              </form>
            </section>
          </div>
          <aside>
            <Panel className="flex flex-col gap-2">
              <h2 className="type-body font-semibold">{t('sync.how')}</h2>
              <ol className="flex list-decimal flex-col gap-1.5 pl-5 type-body-s">
                {Object.values(t.raw('sync.howItems') as Record<string, string>).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ol>
            </Panel>
          </aside>
        </div>
      ) : null}
    </HostFrame>
  );
}
