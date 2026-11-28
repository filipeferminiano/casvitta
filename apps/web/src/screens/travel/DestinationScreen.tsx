import { Breadcrumbs, DataTable, MonthlySeriesChart, StatTile } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';
import type { ReactNode } from 'react';

import { DemoBadge } from '@/components/badges';
import {
  destinationPath,
  peakPath,
  resultsPath,
  type DestinationPage,
  type TravelHome,
} from '@/lib/data/travel';

import { StayCardItem } from './StayCardItem';
import { money } from './travel-format';
import { TravelSearch } from './TravelSearch';

const INVEST_PATH = '/viajar/investir';

export function Block({
  id,
  title,
  lead,
  action,
  children,
}: {
  id: string;
  title: string;
  lead?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-20 flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id={`${id}-title`} className="type-title">
            {title}
          </h2>
          {lead ? <p className="max-w-3xl type-body-s text-fg-muted">{lead}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** The next 12 months as 'YYYY-MM', starting with the current one (the API's month window). */
function monthKeys(today: string): string[] {
  let year = Number(today.slice(0, 4));
  let month = Number(today.slice(5, 7));
  return Array.from({ length: 12 }, () => {
    const key = `${year}-${String(month).padStart(2, '0')}`;
    month += 1;
    if (month === 13) {
      year += 1;
      month = 1;
    }
    return key;
  });
}

/** /viajar/[uf]/[cidade] (VG3, TP1 for beach destinations). */
export async function DestinationScreen({
  page,
  home,
  today,
}: {
  page: DestinationPage;
  home: TravelHome | null;
  today: string;
}) {
  const t = await getTranslations('travel');
  const d = page.destination;
  const beach = d.kind === 'praia';
  const months = Object.values(t.raw('common.months') as Record<string, string>);
  const monthName = (m: number) => months[m - 1] ?? String(m);
  const shown = page.months.filter((m) => m.nightly_median_cents !== null);
  const cheap = [...shown].sort(
    (a, b) => (a.nightly_median_cents ?? 0) - (b.nightly_median_cents ?? 0),
  );
  const airport = page.access?.airports[0];
  const byMonth = new Map(page.months.map((m) => [m.month, m]));
  const points = monthKeys(today).map((key) => {
    const m = byMonth.get(Number(key.slice(5, 7)));
    return { month: key, value: m?.nightly_median_cents ?? null, count: m?.n ?? 0 };
  });

  return (
    <div className="flex flex-col">
      <div className="bg-fg text-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 md:px-8 md:py-12 xl:px-20">
          <Breadcrumbs
            label={t('crumbs.label')}
            tone="inverse"
            renderLink={(href, children) => <Link href={href}>{children}</Link>}
            items={[
              { label: t('crumbs.home'), href: '/' },
              { label: t('crumbs.travel'), href: '/viajar' },
              { label: d.name },
            ]}
          />
          <div className="flex flex-col gap-3">
            <p className="flex items-center gap-3 type-eyebrow text-white/80">
              {t('destination.eyebrow')}
              {page.is_demo ? <DemoBadge /> : null}
            </p>
            <h1 className="max-w-3xl type-display-l text-balance md:type-display-xl">
              {t(beach ? 'destination.titleBeach' : 'destination.title', { name: d.name })}
            </h1>
            <p className="max-w-2xl type-body text-white/85">{t('destination.lead')}</p>
          </div>
          <div className="max-w-5xl">
            <TravelSearch
              destinations={home?.destinations ?? [{ state: d.state, slug: d.slug, name: d.name }]}
              today={today}
              location="destination"
              defaultValue={{ query: `${d.name}, ${d.state}` }}
            />
          </div>
        </div>
      </div>

      <div className="mx-auto flex w-full max-w-7xl flex-col gap-12 px-4 py-10 md:px-8 md:py-12 xl:px-20">
        <section aria-label={t('destination.figures.label', { name: d.name })}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile
              label={t('destination.figures.stays')}
              value={String(page.stays_count)}
              caption={t('destination.figures.staysCaption')}
              highlighted
            />
            <StatTile
              label={t('destination.figures.median')}
              value={page.nightly_median_cents !== null ? money(page.nightly_median_cents) : '—'}
              caption={t('destination.figures.medianCaption')}
            />
            {page.busiest_months.length === 2 ? (
              <StatTile
                label={t('destination.figures.busiest')}
                value={t('destination.figures.busiestValue', {
                  first: monthName(page.busiest_months[0]!),
                  second: monthName(page.busiest_months[1]!),
                })}
              />
            ) : null}
            {airport ? (
              <StatTile
                label={t('destination.figures.access', { name: airport.name })}
                value={t('destination.figures.accessValue', { km: airport.distance_km })}
                caption={t('destination.figures.accessCaption')}
              />
            ) : null}
          </div>
          {page.nightly_median_cents === null ? (
            <p className="mt-3 type-caption">
              {t('destination.belowThreshold', { min: page.median_min_n, count: page.median_n })}
            </p>
          ) : null}
        </section>

        {page.regions.length ? (
          <Block id="regioes" title={t(beach ? 'destination.regionsBeach' : 'destination.regions')}>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {page.regions.map((r) => (
                <li key={r.slug}>
                  <Link
                    href={`${resultsPath(d)}?regiao=${r.slug}`}
                    className="flex h-full flex-col gap-1 rounded-card border border-line bg-panel p-4 hover:border-fg-muted"
                  >
                    <span className="type-body font-semibold">{r.name}</span>
                    <span className="type-body-s text-fg-muted">{r.profile}</span>
                    {r.nightly_median_cents !== null ? (
                      <span className="mt-1 font-mono type-body-s tabular">
                        {t('destination.regionMedian')} {money(r.nightly_median_cents)}
                      </span>
                    ) : null}
                    <span className="mt-auto pt-1 type-caption text-action">
                      {t('destination.regionStays', { count: r.stays_count })}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </Block>
        ) : null}

        <Block id="precos" title={t('destination.months.title')}>
          <MonthlySeriesChart
            points={points}
            formatValue={(v) => money(v)}
            formatMonth={(m) => `${monthName(Number(m.slice(5, 7)))}/${m.slice(0, 4)}`}
            title={t('destination.months.title')}
            description={t('destination.months.description', { min: page.median_min_n })}
            countLabel={t('destination.months.count')}
            valueLabel={t('destination.months.value')}
            monthLabel={t('destination.months.month')}
          />
          {cheap.length >= 2 ? (
            <p className="type-body-s">
              {t('destination.months.summary', {
                cheap: cheap
                  .slice(0, 2)
                  .map((m) => monthName(m.month))
                  .join(' e '),
                expensive: cheap
                  .slice(-2)
                  .reverse()
                  .map((m) => monthName(m.month))
                  .join(' e '),
              })}
            </p>
          ) : null}
        </Block>

        <Block
          id="hospedagens"
          title={t('destination.stays', { name: d.name })}
          action={
            page.stays_count ? (
              <Link
                href={resultsPath(d)}
                className="type-body-s font-semibold text-action hover:underline"
              >
                {t('destination.seeAll', { count: page.stays_count })}{' '}
                <span aria-hidden="true">→</span>
              </Link>
            ) : null
          }
        >
          {page.stays.length ? (
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {page.stays.map((card, i) => (
                <li key={card.code}>
                  <StayCardItem card={card} list="destination" index={i + 1} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-card border border-dashed border-line-dashed p-5 type-body-s text-fg-muted">
              {t('destination.noStays', { name: d.name })}
            </p>
          )}
        </Block>

        {page.events.length ? (
          <Block id="eventos" title={t('destination.events.title')}>
            <DataTable
              caption={t('destination.events.caption')}
              rows={page.events}
              rowKey={(e) => e.name}
              columns={[
                { key: 'event', header: t('destination.events.event'), cell: (e) => e.name },
                {
                  key: 'when',
                  header: t('destination.events.when'),
                  cell: (e) => e.months.map(monthName).join(', '),
                },
                {
                  key: 'effect',
                  header: t('destination.events.effect'),
                  cell: (e) => t(`common.effect.${e.price_effect}`),
                },
              ]}
            />
          </Block>
        ) : null}

        {page.access ? (
          <Block id="como-chegar" title={t('destination.access.title')}>
            <dl className="grid gap-3 sm:grid-cols-3">
              {page.access.airports.map((a) => (
                <div
                  key={a.iata}
                  className="flex flex-col gap-0.5 rounded-card border border-line bg-panel p-4"
                >
                  <dt className="type-body-s font-semibold">
                    {t('destination.access.airport', { name: a.name, iata: a.iata })}
                  </dt>
                  <dd className="font-mono type-body-s tabular">
                    {t('destination.access.distance', { km: a.distance_km })}
                  </dd>
                </div>
              ))}
              {page.access.bus ? (
                <div className="flex flex-col gap-0.5 rounded-card border border-line bg-panel p-4">
                  <dt className="type-body-s font-semibold">{t('destination.access.bus')}</dt>
                  <dd className="type-body-s">{t(`destination.access.${page.access.bus}`)}</dd>
                </div>
              ) : null}
            </dl>
          </Block>
        ) : null}

        <Block id="mais" title={t('destination.more.title')}>
          <div className="grid gap-6 sm:grid-cols-3">
            {page.peak_dates.length ? (
              <nav aria-label={t('destination.more.peaks')} className="flex flex-col gap-2">
                <h3 className="type-eyebrow">{t('destination.more.peaks')}</h3>
                <ul className="flex flex-col gap-1">
                  {page.peak_dates.map((p) => (
                    <li key={`${p.key}-${p.year}`}>
                      <Link
                        href={peakPath(d, p.key)}
                        className="inline-flex min-h-8 items-center type-body-s text-action underline"
                      >
                        {t('destination.more.peak', { peak: p.name, name: d.name })}
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
            ) : null}
            {page.nearby.length ? (
              <nav aria-label={t('destination.more.nearby')} className="flex flex-col gap-2">
                <h3 className="type-eyebrow">{t('destination.more.nearby')}</h3>
                <ul className="flex flex-col gap-1">
                  {page.nearby.map((n) => (
                    <li key={`${n.state}-${n.slug}`}>
                      <Link
                        href={destinationPath(n)}
                        className="inline-flex min-h-8 items-center type-body-s text-action underline"
                      >
                        {t('destination.more.nearbyItem', { name: n.name })}
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
            ) : null}
            <nav aria-label={t('destination.more.invest')} className="flex flex-col gap-2">
              <h3 className="type-eyebrow">{t('destination.more.invest')}</h3>
              <Link
                href={`${INVEST_PATH}/${d.state.toLowerCase()}/${d.slug}`}
                className="inline-flex min-h-8 items-center type-body-s text-action underline"
              >
                {t('destination.more.investItem', { name: d.name })}
              </Link>
            </nav>
          </div>
        </Block>
      </div>
    </div>
  );
}
