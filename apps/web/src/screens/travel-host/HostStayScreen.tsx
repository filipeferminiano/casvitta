'use client';

import { Button, CurrencyInput, Input, Panel, Select, useToast } from '@casvitta/ui';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';

import { track } from '@/lib/analytics';
import {
  TravelHostError,
  useAddBlock,
  useDeleteBlock,
  useHost,
  useHostStay,
  usePublishStay,
  useSetRates,
  useUnpublishStay,
  useUpdateStay,
  type HostBlock,
  type HostStay,
  type RatePeriodIn,
} from '@/lib/data/travel-host';
import { nightPrice } from '@/lib/travel-rates';
import { dayMonth, money } from '@/screens/travel/travel-format';

import { HostFrame } from './HostFrame';

const pad = (n: number) => String(n).padStart(2, '0');
const iso = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`;

/** Block look and label: never color alone (each day says what holds it). */
function blockKind(block: HostBlock): 'casvitta' | 'hold' | 'ical' | 'owner' {
  if (block.source === 'casvitta') return block.hold_until ? 'hold' : 'casvitta';
  return block.source === 'ical' ? 'ical' : 'owner';
}
const BLOCK_CLASS = {
  casvitta: 'border-l-4 border-l-action bg-action-subtle',
  hold: 'border-l-4 border-l-attention bg-attention-subtle',
  ical: 'border-l-4 border-l-ink-500 bg-subtle',
  owner:
    'bg-[repeating-linear-gradient(45deg,var(--color-subtle),var(--color-subtle)_4px,var(--color-panel)_4px,var(--color-panel)_8px)]',
} as const;

/** Imóveis › CV-… › Temporada (TB1): calendar with prices, periods, fees and publishing. */
export function HostStayScreen({ code, today }: { code: string; today: string }) {
  const t = useTranslations('travel.host');
  const tCommon = useTranslations('travel.common');
  const stay = useHostStay(code);
  const data = stay.data;
  return (
    <HostFrame
      eyebrow={t('stay.crumbs', { code })}
      title={t('title.stay')}
      demo={data?.is_demo}
      loading={stay.isLoading}
      error={stay.isError}
      onRetry={() => void stay.refetch()}
      actions={data ? <StayActions stay={data} /> : null}
    >
      {data ? (
        <div className="flex flex-col gap-6">
          <Panel className="flex flex-col gap-1">
            <p className="font-mono type-caption">{data.code}</p>
            <p className="type-body font-semibold">{data.details.title}</p>
            <p className="type-body-s text-fg-muted">
              {data.region ? `${data.region.name}, ` : ''}
              {data.destination.name} ·{' '}
              {tCommon('specs', {
                bedrooms: data.details.bedrooms,
                capacity: data.details.capacity,
              })}
            </p>
          </Panel>
          <MonthCalendar stay={data} today={today} />
          <BlockForm code={code} />
          {/* Saved prices remount the editor with the server's rows. */}
          <RatesEditor key={JSON.stringify(data.rate_periods)} stay={data} />
          <FeesForm stay={data} />
        </div>
      ) : null}
    </HostFrame>
  );
}

function StayActions({ stay }: { stay: HostStay }) {
  const t = useTranslations('travel.host');
  const tBlock = useTranslations('travel.host.onboarding.payout.blockers');
  const host = useHost();
  const publish = usePublishStay(stay.code);
  const unpublish = useUnpublishStay(stay.code);
  const toast = useToast();
  const go = async () => {
    try {
      const out = await publish.mutateAsync();
      if (out.first_publication) {
        track({
          name: 'host_published',
          host_kind: host.data?.kind ?? '',
          booking_mode: 'whatsapp_request',
        });
      }
    } catch (error) {
      toast({ tone: 'neutral', title: error instanceof TravelHostError ? error.message : '' });
    }
  };
  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap gap-2">
        <Button asChild variant="secondary" size="sm">
          <Link href={`/viagens/hospedagens/${stay.code}/sincronizar`}>{t('stay.sync')}</Link>
        </Button>
        <Button asChild variant="secondary" size="sm">
          <a href={`/viajar/hospedagem/${stay.code}`} target="_blank" rel="noopener">
            {t('stay.public')}
          </a>
        </Button>
        {stay.status === 'published' ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => unpublish.mutate()}
            loading={unpublish.isPending}
          >
            {t('stay.unpublish')}
          </Button>
        ) : (
          <Button
            size="sm"
            onClick={() => void go()}
            disabled={stay.publish_blockers.length > 0}
            loading={publish.isPending}
          >
            {t('stay.publish')}
          </Button>
        )}
      </div>
      {stay.status !== 'published' && stay.publish_blockers.length ? (
        <div className="max-w-md type-caption">
          {t('stay.blockers')} {stay.publish_blockers.map((b) => tBlock(b)).join(' ')}
        </div>
      ) : null}
    </div>
  );
}

function MonthCalendar({ stay, today }: { stay: HostStay; today: string }) {
  const t = useTranslations('travel.host.stay');
  const tCommon = useTranslations('travel.common');
  const months = Object.values(tCommon.raw('monthsLong') as Record<string, string>);
  const weekdays = Object.values(tCommon.raw('weekdayNames') as Record<string, string>);
  const remove = useDeleteBlock(stay.code);
  const [cursor, setCursor] = useState({
    year: Number(today.slice(0, 4)),
    month: Number(today.slice(5, 7)),
  });
  const first = new Date(Date.UTC(cursor.year, cursor.month - 1, 1)).getUTCDay();
  const days = new Date(Date.UTC(cursor.year, cursor.month, 0)).getUTCDate();
  const cells = [
    ...Array.from({ length: first }, () => null),
    ...Array.from({ length: days }, (_, i) => i + 1),
  ];
  const move = (delta: number) =>
    setCursor(({ year, month }) => {
      const m = month + delta;
      return m < 1
        ? { year: year - 1, month: 12 }
        : m > 12
          ? { year: year + 1, month: 1 }
          : { year, month: m };
    });
  const blockOn = (day: string) => stay.blocks.find((b) => b.starts_on <= day && day < b.ends_on);
  const label = (b: HostBlock) => {
    const kind = blockKind(b);
    return kind === 'ical'
      ? t('sources.ical', { platform: b.platform ?? '' })
      : t(`sources.${kind}`, { code: b.request_code ?? '' });
  };
  return (
    <section aria-labelledby="calendario" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="calendario" className="type-title">
          {t('monthLabel', { month: months[cursor.month - 1] ?? '', year: String(cursor.year) })}
        </h2>
        <div className="flex gap-1">
          <Button variant="secondary" size="sm" aria-label={t('prev')} onClick={() => move(-1)}>
            <ChevronLeft aria-hidden="true" strokeWidth={1.6} className="size-4" />
          </Button>
          <Button variant="secondary" size="sm" aria-label={t('next')} onClick={() => move(1)}>
            <ChevronRight aria-hidden="true" strokeWidth={1.6} className="size-4" />
          </Button>
        </div>
      </div>
      <ol
        className="grid grid-cols-7 gap-1"
        aria-label={t('monthLabel', {
          month: months[cursor.month - 1] ?? '',
          year: String(cursor.year),
        })}
      >
        {weekdays.map((w) => (
          <li key={w} aria-hidden="true" className="px-1 type-caption">
            {w.slice(0, 3)}
          </li>
        ))}
        {cells.map((d, i) => {
          if (d === null) return <li key={`e${i}`} aria-hidden="true" />;
          const day = iso(cursor.year, cursor.month, d);
          const price = nightPrice(stay.rate_periods, day);
          const block = blockOn(day);
          return (
            <li
              key={day}
              data-day={day}
              data-block={block ? blockKind(block) : 'free'}
              className={`flex min-h-20 flex-col gap-0.5 rounded-chip border border-line p-1.5 ${block ? BLOCK_CLASS[blockKind(block)] : 'bg-panel'} ${day < today ? 'opacity-60' : ''}`}
            >
              <span className="font-mono type-caption text-fg">{d}</span>
              <span className="font-mono text-[12px] leading-4 tabular">
                {price === null
                  ? '—'
                  : price.kind === 'package'
                    ? t('package')
                    : money(price.cents)}
              </span>
              {block ? (
                <span className="mt-auto flex items-center justify-between gap-1 text-[11px] leading-4 font-medium">
                  <span className="truncate">{label(block)}</span>
                  {block.source === 'owner' && block.starts_on === day ? (
                    <button
                      type="button"
                      onClick={() => remove.mutate(block.id)}
                      className="shrink-0 text-action underline"
                      aria-label={`${t('removeBlock')} ${dayMonth(block.starts_on)}–${dayMonth(block.ends_on)}`}
                    >
                      ×
                    </button>
                  ) : null}
                </span>
              ) : null}
            </li>
          );
        })}
      </ol>
      <p className="flex flex-wrap gap-4 type-caption">
        {(['casvitta', 'hold', 'ical', 'owner'] as const).map((k) => (
          <span key={k} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={`inline-block size-3 rounded-chip ${BLOCK_CLASS[k]}`}
            />
            {t(`legend.${k}`)}
          </span>
        ))}
      </p>
    </section>
  );
}

function BlockForm({ code }: { code: string }) {
  const t = useTranslations('travel.host.stay');
  const add = useAddBlock(code);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    add.mutate({ starts_on: String(form.get('start')), ends_on: String(form.get('end')) });
    event.currentTarget.reset();
  };
  return (
    <form onSubmit={submit} aria-label={t('block')} className="flex flex-wrap items-end gap-3">
      <Input name="start" type="date" label={t('blockStart')} required />
      <Input name="end" type="date" label={t('blockEnd')} required />
      <Button type="submit" variant="secondary" loading={add.isPending}>
        {t('blockSave')}
      </Button>
    </form>
  );
}

type Row = RatePeriodIn & { key: string };

function RatesEditor({ stay }: { stay: HostStay }) {
  const t = useTranslations('travel.host.stay.rates');
  const save = useSetRates(stay.code);
  const toast = useToast();
  const toRows = (s: HostStay): Row[] =>
    s.rate_periods.map((p, i) => ({ ...p, key: `${i}-${p.name}` }));
  const [rows, setRows] = useState<Row[]>(() => toRows(stay));
  const update = (key: string, patch: Partial<Row>) =>
    setRows((current) => current.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      await save.mutateAsync(rows.map(({ key: _key, ...period }) => period));
      toast({ tone: 'success', title: t('saved') });
    } catch (error) {
      toast({ tone: 'neutral', title: error instanceof TravelHostError ? error.message : '' });
    }
  };
  return (
    <section aria-labelledby="periodos" className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 id="periodos" className="type-title">
          {t('title')}
        </h2>
        <Button
          variant="secondary"
          size="sm"
          onClick={() =>
            setRows((r) => [
              ...r,
              {
                key: `new-${r.length}`,
                name: '',
                kind: 'season',
                nightly_cents: null,
                min_nights: 2,
                starts_on: null,
                ends_on: null,
              },
            ])
          }
        >
          {t('add')}
        </Button>
      </div>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <ul className="flex flex-col gap-3">
          {rows.map((r) => (
            <li
              key={r.key}
              className="grid grid-cols-2 items-end gap-3 rounded-card border border-line bg-panel p-3 md:grid-cols-[1fr_140px_150px_150px_150px_90px_auto]"
            >
              <Input
                label={t('name')}
                value={r.name}
                onChange={(e) => update(r.key, { name: e.target.value })}
              />
              <Select
                label={t('period')}
                value={r.kind}
                onValueChange={(v) => update(r.key, { kind: v as Row['kind'] })}
                options={(['base', 'weekdays', 'season', 'package'] as const).map((k) => ({
                  value: k,
                  label: t(`kinds.${k}`),
                }))}
              />
              <Input
                label={t('start')}
                type="date"
                value={r.starts_on ?? ''}
                disabled={r.kind === 'base' || r.kind === 'weekdays'}
                onChange={(e) => update(r.key, { starts_on: e.target.value || null })}
              />
              <Input
                label={t('end')}
                type="date"
                value={r.ends_on ?? ''}
                disabled={r.kind === 'base' || r.kind === 'weekdays'}
                onChange={(e) => update(r.key, { ends_on: e.target.value || null })}
              />
              <CurrencyInput
                label={t('price')}
                value={(r.kind === 'package' ? r.package_cents : r.nightly_cents) ?? null}
                onValueChange={(cents) =>
                  update(
                    r.key,
                    r.kind === 'package' ? { package_cents: cents } : { nightly_cents: cents },
                  )
                }
              />
              <Input
                label={t('min')}
                type="number"
                min={1}
                value={r.min_nights ?? 1}
                onChange={(e) =>
                  update(r.key, {
                    min_nights: Number(e.target.value) || 1,
                    weekdays: r.kind === 'weekdays' ? (r.weekdays ?? [5, 6]) : null,
                  })
                }
              />
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setRows((all) => all.filter((x) => x.key !== r.key))}
              >
                {t('remove')}
              </Button>
            </li>
          ))}
        </ul>
        <div>
          <Button type="submit" loading={save.isPending}>
            {t('save')}
          </Button>
        </div>
      </form>
    </section>
  );
}

function FeesForm({ stay }: { stay: HostStay }) {
  const t = useTranslations('travel.host');
  const tPrices = useTranslations('travel.host.onboarding.prices');
  const tStay = useTranslations('travel.stay');
  const update = useUpdateStay(stay.code);
  const toast = useToast();
  const [cleaning, setCleaning] = useState(stay.details.cleaning_fee_cents ?? null);
  const [deposit, setDeposit] = useState(stay.details.deposit_cents ?? null);
  const [tax, setTax] = useState(stay.details.tourism_tax_cents ?? null);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await update.mutateAsync({
        cleaning_fee_cents: cleaning,
        deposit_cents: deposit,
        tourism_tax_cents: tax,
        checkin_time: String(form.get('checkin_time')),
        checkout_time: String(form.get('checkout_time')),
        max_pets: Number(form.get('max_pets') ?? 0),
      });
      toast({ tone: 'success', title: t('stay.fees.saved') });
    } catch (error) {
      toast({ tone: 'neutral', title: error instanceof TravelHostError ? error.message : '' });
    }
  };
  return (
    <section aria-labelledby="taxas" className="flex flex-col gap-3">
      <h2 id="taxas" className="type-title">
        {t('stay.fees.title')}
      </h2>
      <form onSubmit={submit} className="grid gap-4 md:grid-cols-3">
        <CurrencyInput label={tPrices('cleaning')} value={cleaning} onValueChange={setCleaning} />
        <CurrencyInput label={tPrices('deposit')} value={deposit} onValueChange={setDeposit} />
        <CurrencyInput
          label={tPrices('tourismTax')}
          help={tPrices('tourismTaxHelp')}
          value={tax}
          onValueChange={setTax}
        />
        <Input
          name="checkin_time"
          type="time"
          label={tStay('price.checkin')}
          defaultValue={stay.details.checkin_time ?? '14:00'}
        />
        <Input
          name="checkout_time"
          type="time"
          label={tStay('price.checkout')}
          defaultValue={stay.details.checkout_time ?? '11:00'}
        />
        <Input
          name="max_pets"
          type="number"
          min={0}
          max={10}
          label={tStay('rules.pets')}
          defaultValue={stay.details.max_pets ?? 0}
        />
        <div className="md:col-span-3">
          <Button type="submit" loading={update.isPending}>
            {t('stay.fees.save')}
          </Button>
        </div>
      </form>
    </section>
  );
}
