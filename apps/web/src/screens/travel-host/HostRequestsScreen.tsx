'use client';

import { Button, Input, Panel, StatusPill, useToast } from '@casvitta/ui';
import { Check, X } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';

import { track } from '@/lib/analytics';
import {
  TravelHostError,
  useHostRequests,
  useRespondRequest,
  type HostRequest,
} from '@/lib/data/travel-host';
import { formatTime } from '@/lib/format';
import { fullDate, money } from '@/screens/travel/travel-format';

import { HostFrame, REQUEST_TONE, shortRange } from './HostFrame';

/** Viagens › Pedidos (TB2): accept (24 h hold), propose dates, decline, register the deposit. */
export function HostRequestsScreen() {
  const t = useTranslations('travel.host');
  const requests = useHostRequests();
  const [selected, setSelected] = useState<string | null>(null);
  const rows = requests.data ?? [];
  const current = rows.find((r) => r.code === selected) ?? rows[0];
  return (
    <HostFrame
      title={t('title.requests')}
      lead={t('requests.lead')}
      demo={rows.some((r) => r.is_demo)}
      loading={requests.isLoading}
      error={requests.isError}
      onRetry={() => void requests.refetch()}
    >
      {rows.length ? (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
          <div className="overflow-x-auto rounded-card border border-line bg-panel">
            <table className="w-full">
              <caption className="sr-only">{t('requests.caption')}</caption>
              <thead className="bg-paper text-left type-caption">
                <tr>
                  {(['who', 'stay', 'dates', 'total', 'status'] as const).map((c) => (
                    <th
                      key={c}
                      scope="col"
                      className={`px-4 py-2 font-medium ${c === 'total' ? 'text-right' : ''}`}
                    >
                      {t(`requests.${c}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.code}
                    aria-selected={r.code === current?.code}
                    className="border-t border-line aria-selected:bg-action-subtle"
                  >
                    <td className="px-4 py-3 type-body-s">
                      <button
                        type="button"
                        onClick={() => setSelected(r.code)}
                        className="min-h-11 text-left font-semibold text-action underline-offset-2 hover:underline"
                      >
                        {r.guest_name}
                      </button>
                    </td>
                    <td className="px-4 py-3 font-mono type-body-s">{r.stay_code}</td>
                    <td className="px-4 py-3 font-mono type-body-s tabular">
                      {t('requests.datesValue', {
                        start: shortRange(r.checkin, r.checkout).split('–')[0]!,
                        end: shortRange(r.checkin, r.checkout).split('–')[1]!,
                        guests: r.adults + r.children,
                      })}
                    </td>
                    <td className="px-4 py-3 text-right font-mono type-body-s tabular">
                      {r.total_cents ? money(r.total_cents) : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusPill tone={REQUEST_TONE[r.status]}>
                        {r.status === 'conflict' &&
                        r.status_reason &&
                        r.status_reason !== 'casvitta'
                          ? t('requests.conflictWith', { platform: r.status_reason })
                          : t(`requests.statuses.${r.status}`)}
                      </StatusPill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {current ? <RequestPanel request={current} /> : null}
        </div>
      ) : (
        <p className="rounded-card border border-dashed border-line-dashed p-5 type-body-s text-fg-muted">
          {t('requests.empty')}
        </p>
      )}
    </HostFrame>
  );
}

function Checkline({ ok, yes, no }: { ok: boolean; yes: string; no: string }) {
  const Icon = ok ? Check : X;
  return (
    <li className="flex gap-2 type-body-s">
      <Icon
        aria-hidden="true"
        strokeWidth={1.6}
        className={`mt-0.5 size-4 shrink-0 ${ok ? 'text-success' : 'text-danger'}`}
      />
      <span>{ok ? yes : no}</span>
    </li>
  );
}

function RequestPanel({ request }: { request: HostRequest }) {
  const t = useTranslations('travel.host.requests');
  const tStatus = useTranslations('travel.host.requests.statuses');
  const respond = useRespondRequest();
  const toast = useToast();
  const [mode, setMode] = useState<'idle' | 'decline' | 'propose'>('idle');
  const run = async (input: Parameters<typeof respond.mutateAsync>[0]) => {
    try {
      const out = await respond.mutateAsync(input);
      if (input.action !== 'deposit') {
        track({
          name: 'respond_booking_request',
          action: input.action === 'propose' ? 'propose_dates' : input.action,
          response_minutes: out.response_minutes,
        });
      }
      setMode('idle');
    } catch (error) {
      toast({
        tone: 'neutral',
        title: error instanceof TravelHostError && error.message ? error.message : t('noPayments'),
      });
    }
  };
  const decline = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get('reason') ?? '').trim();
    if (reason.length >= 3) void run({ action: 'decline', code: request.code, reason });
  };
  const propose = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run({
      action: 'propose',
      code: request.code,
      checkin: String(form.get('checkin')),
      checkout: String(form.get('checkout')),
    });
  };
  const proposed = request.status_reason?.startsWith('proposed:')
    ? request.status_reason.split(':').slice(1)
    : null;
  return (
    <Panel
      className="flex flex-col gap-4 self-start"
      aria-label={`${request.guest_name} · ${request.stay_code}`}
    >
      <header className="flex items-center justify-between gap-3">
        <h2 className="type-title">
          {request.guest_name} · <span className="font-mono">{request.stay_code}</span>
        </h2>
        <StatusPill tone={REQUEST_TONE[request.status]}>{tStatus(request.status)}</StatusPill>
      </header>
      <dl className="divide-y divide-line">
        {[
          [
            t('detail.dates'),
            t('detail.datesValue', {
              start: fullDate(request.checkin),
              end: fullDate(request.checkout),
              nights: request.nights,
            }),
          ],
          [
            t('detail.guests'),
            t('detail.guestsValue', { adults: request.adults, children: request.children }),
          ],
          [t('detail.total'), request.total_cents ? money(request.total_cents) : '—'],
          ...(request.deposit_cents ? [[t('detail.deposit'), money(request.deposit_cents)]] : []),
        ].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 py-2">
            <dt className="type-body-s text-fg-strong">{label}</dt>
            <dd className="text-right type-body-s font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <ul className="flex flex-col gap-1.5">
        <Checkline
          ok={request.checks.dates_free}
          yes={t('detail.checks.dates_free')}
          no={t('detail.checks.dates_taken')}
        />
        <Checkline
          ok={request.checks.within_capacity}
          yes={t('detail.checks.within_capacity')}
          no={t('detail.checks.over_capacity')}
        />
        <Checkline
          ok={request.checks.minimum_ok}
          yes={t('detail.checks.minimum_ok')}
          no={t('detail.checks.minimum_not_ok')}
        />
      </ul>
      {proposed ? (
        <p className="type-body-s">
          {t('detail.proposed', { start: fullDate(proposed[0]!), end: fullDate(proposed[1]!) })}
        </p>
      ) : null}
      {request.status === 'new' && mode === 'idle' ? (
        <>
          <div className="rounded-control bg-subtle px-3 py-2">
            <p className="type-body-s font-semibold">{t('detail.onAccept')}</p>
            <p className="type-body-s">{t('detail.onAcceptText')}</p>
          </div>
          <Button
            onClick={() => void run({ action: 'accept', code: request.code })}
            loading={respond.isPending}
          >
            {t('detail.accept')}
          </Button>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setMode('propose')}>
              {t('detail.propose')}
            </Button>
            <Button variant="ghost" onClick={() => setMode('decline')}>
              {t('detail.decline')}
            </Button>
          </div>
        </>
      ) : null}
      {request.status === 'conflict' && mode === 'idle' ? (
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setMode('propose')}>
            {t('detail.propose')}
          </Button>
          <Button variant="ghost" onClick={() => setMode('decline')}>
            {t('detail.decline')}
          </Button>
        </div>
      ) : null}
      {request.status === 'contract_sent' ? (
        <>
          {request.hold_until ? (
            <p className="type-body-s">
              {t('detail.held', {
                date: fullDate(request.hold_until.slice(0, 10)),
                time: formatTime(new Date(request.hold_until)),
              })}
            </p>
          ) : null}
          <p className="type-body-s">{t('detail.depositPrompt')}</p>
          <Button
            onClick={() => void run({ action: 'deposit', code: request.code })}
            loading={respond.isPending}
          >
            {t('detail.registerDeposit')}
          </Button>
          <Button variant="ghost" onClick={() => setMode('decline')}>
            {t('detail.decline')}
          </Button>
        </>
      ) : null}
      {mode === 'decline' ? (
        <form onSubmit={decline} className="flex flex-col gap-3">
          <Input name="reason" label={t('detail.declineReason')} minLength={3} required />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" loading={respond.isPending}>
              {t('detail.confirmDecline')}
            </Button>
            <Button variant="ghost" onClick={() => setMode('idle')}>
              {t('detail.cancel')}
            </Button>
          </div>
        </form>
      ) : null}
      {mode === 'propose' ? (
        <form onSubmit={propose} className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-3">
            <Input name="checkin" type="date" label={t('detail.proposeCheckin')} required />
            <Input name="checkout" type="date" label={t('detail.proposeCheckout')} required />
          </div>
          <Button type="submit" loading={respond.isPending}>
            {t('detail.sendProposal')}
          </Button>
        </form>
      ) : null}
      {request.conversation_id ? (
        <Link
          href={`/conversas?c=${request.conversation_id}`}
          className="type-body-s text-action underline"
        >
          {t('detail.conversation')}
        </Link>
      ) : null}
      <p className="type-caption">{t('detail.noPayments')}</p>
    </Panel>
  );
}
