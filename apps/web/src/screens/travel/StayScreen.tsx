import {
  AvailabilityCalendar,
  Badge,
  Breadcrumbs,
  Callout,
  DataTable,
  PhotoPlaceholder,
  SourceBadge,
  StayPriceBox,
  type CalendarMonth,
  type PriceRow,
} from '@casvitta/ui';
import { Check } from 'lucide-react';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { DemoBadge } from '@/components/badges';
import { TrackOnMount } from '@/components/TrackOnMount';
import { toValue } from '@/lib/analytics';
import { destinationPath, type StayDetail } from '@/lib/data/travel';
import { MAX_GUESTS } from '@/lib/travel-search-params';

import { StayRequestPanel } from './StayRequestPanel';
import { dayMonth, fullDate, money, previousDay } from './travel-format';

const GUIDE_PATH = '/viajar/seguranca';

function calendarMonths(start: string): CalendarMonth[] {
  const year = Number(start.slice(0, 4));
  const month = Number(start.slice(5, 7));
  return [
    { year, month },
    month === 12 ? { year: year + 1, month: 1 } : { year, month: month + 1 },
  ];
}

/** /viajar/hospedagem/[codigo] in WhatsApp-request mode (TP3). Protected mode is deferred. */
export async function StayScreen({
  stay,
  today,
  guests,
}: {
  stay: StayDetail;
  today: string;
  guests: number;
}) {
  const t = await getTranslations('travel');
  const card = stay.card;
  const d = card.destination;
  const quote = card.quote;
  const months = Object.values(t.raw('common.monthsLong') as Record<string, string>);
  const notInformed = t('common.notInformed');
  const place = card.region
    ? t('common.place', { region: card.region.name, destination: d.name })
    : d.name;
  const problem = stay.quote_problem;

  const rows: PriceRow[] = quote
    ? [
        ...quote.lines.map((line, i) => ({
          key: `line-${i}`,
          label:
            line.kind === 'package'
              ? t('stay.price.packageLine', { name: line.name })
              : t('stay.price.nightlyLine', { name: line.name, nights: line.nights }),
          value: money(line.amount_cents),
        })),
        {
          key: 'cleaning',
          label: t('stay.price.cleaning'),
          value: quote.cleaning_cents !== null ? money(quote.cleaning_cents) : notInformed,
        },
        {
          key: 'tax',
          label: t('stay.price.tourismTax'),
          value: quote.tourism_tax_cents !== null ? money(quote.tourism_tax_cents) : notInformed,
        },
      ]
    : [];
  const onlyPackage = quote && quote.lines.length === 1 && quote.lines[0]!.kind === 'package';

  const hostVerifiedLine =
    card.host.kind === 'broker' ? t('stay.host.creci') : t(`stay.host.${card.host.kind}`);
  const initials = card.host.display_name
    .split(' ')
    .map((w) => w[0])
    .slice(0, 2)
    .join('');

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 md:px-8 md:py-8 xl:px-20">
      <TrackOnMount
        event={{
          name: 'view_item',
          item_id: card.code,
          item_category: 'stay',
          transaction: 'stay',
          neighborhood: card.region?.slug ?? '',
          booking_mode: card.booking_mode,
          source_kind: card.host.source_kind,
          is_demo: card.is_demo,
          value: quote ? toValue(quote.total_cents) : 0,
          currency: 'BRL',
        }}
      />
      <Breadcrumbs
        label={t('crumbs.label')}
        renderLink={(href, children) => <Link href={href}>{children}</Link>}
        items={[
          { label: t('crumbs.home'), href: '/' },
          { label: t('crumbs.travel'), href: '/viajar' },
          { label: d.name, href: destinationPath(d) },
          { label: card.code },
        ]}
      />
      {!stay.requests_open ? (
        <Callout tone="attention" title={t('stay.unverified.title')}>
          <p>{t('stay.unverified.text')}</p>
          <p className="mt-1 font-semibold">{t('stay.unverified.status')}</p>
        </Callout>
      ) : null}

      <div className="grid gap-2 md:grid-cols-4 md:grid-rows-2">
        <PhotoPlaceholder
          label={t('stay.photoMain')}
          className="aspect-[16/10] md:col-span-2 md:row-span-2 md:aspect-auto"
        />
        {[1, 2, 3, 4].map((i) => (
          <PhotoPlaceholder
            key={i}
            label={t('stay.photo')}
            className="hidden aspect-[16/10] md:block"
          />
        ))}
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="flex min-w-0 flex-col gap-8">
          <header className="flex flex-col gap-2">
            <p className="flex flex-wrap items-center gap-2 font-mono type-caption">
              {card.code} · {place}
              <SourceBadge kind={card.host.source_kind}>
                {t(`common.source.${card.host.source_kind}`)}
              </SourceBadge>
              {card.is_demo ? <DemoBadge /> : null}
            </p>
            <h1 className="type-display-l text-balance">{card.title}</h1>
            <ul className="flex flex-wrap gap-x-5 gap-y-1 type-body-s">
              <li>
                <strong>{card.bedrooms}</strong>{' '}
                {t('stay.specs.bedrooms', { count: card.bedrooms })}
              </li>
              <li>
                <strong>{card.capacity}</strong> {t('stay.specs.guests', { count: card.capacity })}
              </li>
              <li>
                <strong>{stay.bathrooms}</strong>{' '}
                {t('stay.specs.bathrooms', { count: stay.bathrooms })}
              </li>
              {stay.parking ? (
                <li>
                  <strong>{stay.parking}</strong> {t('stay.specs.parking', { count: stay.parking })}
                </li>
              ) : null}
              {stay.beach_distance_m !== null ? (
                <li>
                  <strong>
                    {stay.beach_distance_m === 0
                      ? t('stay.specs.beachfront')
                      : t('stay.specs.beachValue', { m: stay.beach_distance_m })}
                  </strong>{' '}
                  {stay.beach_distance_m === 0 ? null : t('stay.specs.beach')}
                </li>
              ) : null}
            </ul>
            <p className="max-w-3xl type-body text-fg-strong">{stay.description}</p>
            {card.amenities.length ? (
              <ul className="flex flex-wrap gap-2">
                {card.amenities.map((a) => (
                  <li key={a} className="rounded-pill bg-subtle px-3 py-1 type-caption text-fg">
                    {t(`common.amenities.${a}`)}
                  </li>
                ))}
              </ul>
            ) : null}
          </header>

          {stay.condo_statement !== 'not_applicable' ? (
            <Callout
              tone={
                stay.condo_statement === 'allows'
                  ? 'info'
                  : stay.condo_statement === 'forbids'
                    ? 'risk'
                    : 'attention'
              }
            >
              <strong>{t(`stay.condo.${stay.condo_statement}`)}</strong>{' '}
              {stay.condo_statement === 'allows'
                ? stay.condo_statement_on
                  ? t('stay.condo.declaredOn', {
                      date: `${stay.condo_statement_on.slice(5, 7)}/${stay.condo_statement_on.slice(0, 4)}`,
                    })
                  : t('stay.condo.declared')
                : null}{' '}
              <Link href={`${GUIDE_PATH}#condominio`} className="text-action underline">
                {t('stay.condo.whatMeans')}
              </Link>
            </Callout>
          ) : null}

          <AvailabilityCalendar
            months={calendarMonths(quote?.checkin ?? today)}
            blocked={stay.blocked}
            selected={quote ? { checkin: quote.checkin, checkout: quote.checkout } : null}
            today={today}
            labels={{
              title: t('stay.calendar.title'),
              weekdays: Object.values(t.raw('common.weekdays') as Record<string, string>),
              weekdayNames: Object.values(t.raw('common.weekdayNames') as Record<string, string>),
              monthName: (m) =>
                t('stay.calendar.month', { month: months[m.month - 1]!, year: String(m.year) }),
              taken: t('stay.calendar.taken'),
              selected: t('stay.calendar.selected'),
            }}
          />

          <section aria-labelledby="precos-title" className="flex flex-col gap-3">
            <h2 id="precos-title" className="type-title">
              {t('stay.rates.title')}
            </h2>
            <DataTable
              caption={t('stay.rates.caption')}
              rows={stay.rate_periods}
              rowKey={(p) => `${p.kind}-${p.name}-${p.starts_on ?? ''}`}
              columns={[
                {
                  key: 'period',
                  header: t('stay.rates.period'),
                  cell: (p) =>
                    p.starts_on && p.ends_on
                      ? t('stay.rates.season', {
                          name: p.name,
                          start: dayMonth(p.starts_on),
                          // A season lists its nights (the last one); a package its check-out day.
                          end: dayMonth(p.kind === 'season' ? previousDay(p.ends_on) : p.ends_on),
                        })
                      : p.name,
                },
                {
                  key: 'value',
                  header: t('stay.rates.value'),
                  numeric: true,
                  cell: (p) =>
                    p.kind === 'package' && p.package_cents !== null
                      ? t('stay.rates.package', { price: money(p.package_cents) })
                      : p.nightly_cents !== null
                        ? t('stay.rates.nightly', { price: money(p.nightly_cents) })
                        : notInformed,
                },
                {
                  key: 'min',
                  header: t('stay.rates.min'),
                  cell: (p) => t('common.nights', { count: p.min_nights }),
                },
              ]}
            />
          </section>

          <section aria-labelledby="regras-title" className="flex flex-col gap-3">
            <h2 id="regras-title" className="type-title">
              {t('stay.rules.title')}
            </h2>
            <dl className="divide-y divide-line">
              {[
                [
                  t('stay.rules.cleaning'),
                  stay.cleaning_fee_cents !== null
                    ? t('stay.rules.cleaningValue', { price: money(stay.cleaning_fee_cents) })
                    : notInformed,
                ],
                [
                  t('stay.rules.deposit'),
                  stay.deposit_cents !== null
                    ? stay.deposit_return_days
                      ? t('stay.rules.depositValue', {
                          price: money(stay.deposit_cents),
                          days: stay.deposit_return_days,
                        })
                      : t('stay.rules.depositNoDays', { price: money(stay.deposit_cents) })
                    : notInformed,
                ],
                [
                  t('stay.rules.tourismTax'),
                  stay.tourism_tax_cents !== null ? money(stay.tourism_tax_cents) : notInformed,
                ],
                [
                  t('stay.rules.times'),
                  t('stay.rules.timesValue', {
                    checkin: stay.checkin_time,
                    checkout: stay.checkout_time,
                  }),
                ],
                [t('stay.rules.pets'), t('stay.rules.petsValue', { count: stay.max_pets })],
                [
                  t('stay.rules.parties'),
                  stay.parties_allowed ? t('stay.rules.partiesYes') : t('stay.rules.partiesNo'),
                ],
                ...(stay.quiet_from && stay.quiet_to
                  ? [
                      [
                        t('stay.rules.quiet'),
                        t('stay.rules.quietValue', { from: stay.quiet_from, to: stay.quiet_to }),
                      ],
                    ]
                  : []),
                [
                  t('stay.rules.cancellation'),
                  stay.cancellation_policy
                    ? t(`stay.rules.policies.${stay.cancellation_policy}`)
                    : notInformed,
                ],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 py-2.5">
                  <dt className="type-body-s text-fg-strong">{label}</dt>
                  <dd className="text-right type-body-s font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section
            aria-labelledby="sinal-title"
            className="flex flex-col gap-3 rounded-card border border-line bg-panel p-5"
          >
            <h2 id="sinal-title" className="type-body font-semibold">
              {t('stay.beforeDeposit.title')}
            </h2>
            <ul className="flex flex-col gap-2">
              {[
                card.host.creci
                  ? t('stay.beforeDeposit.creci', { name: card.host.display_name })
                  : t('stay.beforeDeposit.code', { code: card.code }),
                t('stay.beforeDeposit.contract'),
                t('stay.beforeDeposit.pay'),
              ].map((item) => (
                <li key={item} className="flex gap-2 type-body-s">
                  <Check
                    aria-hidden="true"
                    strokeWidth={1.6}
                    className="mt-0.5 size-4 shrink-0 text-success"
                  />
                  {item}
                </li>
              ))}
            </ul>
            <Link
              href={GUIDE_PATH}
              className="type-body-s font-semibold text-action hover:underline"
            >
              {t('stay.beforeDeposit.guide')} <span aria-hidden="true">→</span>
            </Link>
          </section>
        </div>

        <aside className="lg:sticky lg:top-4 lg:self-start">
          <StayPriceBox
            amount={
              quote
                ? money(onlyPackage ? quote.lines[0]!.amount_cents : quote.total_cents)
                : card.from_nightly_cents
                  ? money(card.from_nightly_cents)
                  : notInformed
            }
            caption={
              quote
                ? onlyPackage
                  ? t('stay.price.packageCaption', {
                      name: quote.lines[0]!.name,
                      nights: quote.nights,
                    })
                  : t('stay.price.totalCaption', { nights: quote.nights })
                : t('stay.price.fromCaption')
            }
            facts={
              <form
                method="get"
                className="grid grid-cols-2 gap-px overflow-hidden rounded-control border border-line bg-line"
              >
                <label className="flex flex-col bg-panel px-3 py-2">
                  <span className="type-caption">{t('stay.price.checkin')}</span>
                  <input
                    type="date"
                    name="entrada"
                    min={today}
                    defaultValue={quote?.checkin ?? ''}
                    className="type-body-s font-semibold"
                  />
                </label>
                <label className="flex flex-col bg-panel px-3 py-2">
                  <span className="type-caption">{t('stay.price.checkout')}</span>
                  <input
                    type="date"
                    name="saida"
                    min={today}
                    defaultValue={quote?.checkout ?? ''}
                    className="type-body-s font-semibold"
                  />
                </label>
                <label className="flex flex-col bg-panel px-3 py-2">
                  <span className="type-caption">{t('stay.price.guests')}</span>
                  <select
                    name="hospedes"
                    defaultValue={String(guests)}
                    className="type-body-s font-semibold"
                  >
                    {Array.from(
                      { length: Math.min(card.capacity, MAX_GUESTS) },
                      (_, i) => i + 1,
                    ).map((n) => (
                      <option key={n} value={n}>
                        {t('common.guests', { count: n })}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="submit"
                  className="min-h-11 bg-panel px-3 type-body-s font-semibold text-action hover:bg-subtle"
                >
                  {t('stay.price.see')}
                </button>
              </form>
            }
            rows={rows}
            total={
              quote
                ? { key: 'total', label: t('stay.price.total'), value: money(quote.total_cents) }
                : undefined
            }
            after={
              quote && quote.deposit_cents !== null
                ? [
                    {
                      key: 'deposit',
                      label: t('stay.price.deposit'),
                      value: money(quote.deposit_cents),
                    },
                  ]
                : undefined
            }
            notice={
              problem ? (
                <p
                  role="alert"
                  className="rounded-control bg-attention-subtle px-3 py-2 type-body-s text-fg-strong"
                >
                  {t(`stay.problems.${problem.code}`, {
                    package: problem.package ?? '',
                    start: problem.package_starts_on ? fullDate(problem.package_starts_on) : '',
                    end: problem.package_ends_on ? fullDate(problem.package_ends_on) : '',
                    count: problem.min_nights ?? problem.capacity ?? 0,
                  })}
                </p>
              ) : !quote ? (
                <p className="type-caption">{t('stay.price.chooseDates')}</p>
              ) : null
            }
            action={
              quote && stay.requests_open ? (
                <StayRequestPanel
                  code={card.code}
                  hostName={card.host.display_name.split(' ')[0] ?? card.host.display_name}
                  checkin={quote.checkin}
                  checkout={quote.checkout}
                  guests={quote.guests}
                  nights={quote.nights}
                  totalCents={quote.total_cents}
                  bookingMode={card.booking_mode}
                  capacity={card.capacity}
                />
              ) : null
            }
            host={
              <div className="flex items-center gap-3">
                <span
                  aria-hidden="true"
                  className="flex size-11 items-center justify-center rounded-pill border border-line bg-subtle type-body-s font-semibold"
                >
                  {initials}
                </span>
                <div className="flex flex-col gap-0.5">
                  <span className="type-body-s font-semibold">{card.host.display_name}</span>
                  {card.host.creci ? <Badge variant="creci">{card.host.creci}</Badge> : null}
                  {card.host.verified ? (
                    <span className="type-caption text-success">{hostVerifiedLine}</span>
                  ) : null}
                </div>
              </div>
            }
          />
        </aside>
      </div>
    </div>
  );
}
