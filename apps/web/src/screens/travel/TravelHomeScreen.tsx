import {
  Breadcrumbs,
  Button,
  DataTable,
  PhotoPlaceholder,
  type TripSearchShortcut,
} from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';
import type { ReactNode } from 'react';

import { DemoBadge } from '@/components/badges';
import {
  destinationPath,
  type DestinationCard,
  type DestinationKind,
  type MacroRegion,
  type PeakDateOut,
  type TravelHome,
} from '@/lib/data/travel';
import { formatBRL, formatNumber } from '@/lib/format';
import { formatRange } from '@/lib/travel-dates';

import { TravelSearch } from './TravelSearch';

const KINDS: DestinationKind[] = ['praia', 'serra', 'campo', 'cidade'];
const MACRO_REGIONS: MacroRegion[] = ['sudeste', 'sul', 'nordeste', 'centro_oeste_norte'];
const PEAK_SHORTCUTS = 3;

export const HOSTS_PATH = '/viajar/anunciar';
const GUIDE_PATH = '/viajar/seguranca';
const INVEST_PATH = '/viajar/investir';
const HOME_PATH = '/viajar';

function Section({
  id,
  title,
  lead,
  action,
  children,
}: {
  id?: string;
  title: string;
  lead?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  const headingId = id ? `${id}-title` : undefined;
  return (
    <section id={id} aria-labelledby={headingId} className="flex scroll-mt-20 flex-col gap-4">
      <div className="flex items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 id={headingId} className="type-title">
            {title}
          </h2>
          {lead ? <p className="type-body-s text-fg-muted">{lead}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

async function DestinationTile({ card }: { card: DestinationCard }) {
  const t = await getTranslations('travel');
  return (
    <li>
      <Link
        href={destinationPath(card)}
        className="flex h-full flex-col overflow-hidden rounded-card border border-line bg-panel hover:border-fg-muted focus-visible:outline-2 focus-visible:outline-focus"
      >
        <PhotoPlaceholder label={t('home.trending.photo')} className="aspect-[16/9]" />
        <div className="flex flex-col gap-0.5 p-3">
          <span className="flex items-center gap-2 type-body-s font-semibold text-fg">
            {t('home.trending.place', { name: card.name, state: card.state })}
            {card.is_demo ? <DemoBadge /> : null}
          </span>
          <span className="type-caption">
            {t(`kinds.${card.kind}`)}
            {card.stays_count > 0
              ? ` · ${t('home.trending.stays', { count: card.stays_count })}`
              : null}
          </span>
          {card.nightly_median_cents !== null ? (
            <span className="font-mono type-caption text-fg tabular">
              {t('home.trending.median', { price: formatBRL(card.nightly_median_cents) })}
            </span>
          ) : null}
        </div>
      </Link>
    </li>
  );
}

function peakShortcuts(peaks: PeakDateOut[], label: (p: PeakDateOut) => string) {
  return peaks.slice(0, PEAK_SHORTCUTS).map((p): TripSearchShortcut => ({
    id: `${p.key}-${p.year}`,
    label: label(p),
    checkin: p.starts_on,
    checkout: p.ends_on,
  }));
}

/** /viajar (VG2). Protected booking is not offered (deviation, DEVIATIONS.md). */
export async function TravelHomeScreen({
  home,
  today,
  kind,
}: {
  home: TravelHome;
  today: string;
  kind: DestinationKind | null;
}) {
  const t = await getTranslations('travel');
  const hasDemo = home.destinations.some((d) => d.is_demo);
  const showFree = home.peak_dates.some((p) => p.free_stays_count !== null);
  // "Carnaval 2027": the year only when the window is not this calendar year's.
  const thisYear = Number(today.slice(0, 4));
  const shortcuts: TripSearchShortcut[] = [
    ...peakShortcuts(home.peak_dates, (p) =>
      p.key === 'reveillon' || p.year === thisYear
        ? t('search.shortcut.peak', { name: p.name })
        : t('search.shortcut.peakYear', { name: p.name, year: String(p.year) }),
    ),
    { id: 'pet', label: t('search.shortcut.pet'), filter: 'pet' },
    { id: 'beachfront', label: t('search.shortcut.beachfront'), filter: 'beachfront' },
  ];
  const listed = kind ? home.destinations.filter((d) => d.kind === kind) : home.destinations;

  return (
    <div className="flex flex-col">
      <div className="bg-fg text-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 md:px-8 md:py-14 xl:px-20">
          <Breadcrumbs
            label={t('crumbs.label')}
            tone="inverse"
            renderLink={(href, children) => <Link href={href}>{children}</Link>}
            items={[{ label: t('crumbs.home'), href: '/' }, { label: t('crumbs.travel') }]}
          />
          <div className="flex flex-col gap-3">
            <p className="flex items-center gap-3 type-eyebrow text-white/80">
              {t('home.eyebrow')}
              {hasDemo ? <DemoBadge /> : null}
            </p>
            <h1 className="max-w-xl type-display-xl text-balance">{t('home.title')}</h1>
            <p className="max-w-2xl type-body text-white/85">{t('home.lead')}</p>
          </div>
          <div id="busca" className="max-w-5xl scroll-mt-20">
            <h2 className="sr-only">{t('search.label')}</h2>
            <TravelSearch
              destinations={home.destinations}
              today={today}
              location="travel_home"
              shortcuts={shortcuts}
            />
          </div>
        </div>
      </div>

      <div className="mx-auto flex w-full max-w-7xl flex-col gap-12 px-4 py-10 md:px-8 md:py-14 xl:px-20">
        {home.trending.length ? (
          <Section
            id="em-alta"
            title={t('home.trending.title')}
            action={
              <Link
                href="#destinos"
                className="type-body-s font-semibold text-action hover:underline"
              >
                {t('home.trending.seeAll')} <span aria-hidden="true">→</span>
              </Link>
            }
          >
            <ul className="grid grid-cols-2 gap-3 md:gap-4 lg:grid-cols-4">
              {home.trending.map((card) => (
                <DestinationTile key={`${card.state}-${card.slug}`} card={card} />
              ))}
            </ul>
          </Section>
        ) : null}

        <Section title={t('home.everything.title')}>
          <ul className="grid gap-4 md:grid-cols-2">
            {(
              [
                ['stay', '#busca'],
                ['invest', INVEST_PATH],
              ] as const
            ).map(([key, href]) => (
              <li
                key={key}
                className="flex flex-col gap-1 rounded-card border border-line bg-panel p-4"
              >
                <h3 className="type-body font-semibold">{t(`home.everything.${key}.title`)}</h3>
                <p className="type-body-s text-fg-muted">{t(`home.everything.${key}.text`)}</p>
                <Link href={href} className="type-body-s font-semibold text-action hover:underline">
                  {t(`home.everything.${key}.cta`)} <span aria-hidden="true">→</span>
                </Link>
              </li>
            ))}
          </ul>
        </Section>

        <Section title={t('home.tripTypes.title')}>
          <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {KINDS.map((k) => {
              const count = home.destinations.filter((d) => d.kind === k).length;
              if (!count) return null;
              const current = kind === k;
              return (
                <li key={k}>
                  <Link
                    href={current ? `${HOME_PATH}#destinos` : `${HOME_PATH}?tipo=${k}#destinos`}
                    aria-current={current ? 'true' : undefined}
                    className="flex min-h-16 flex-col justify-center rounded-card border border-line bg-panel px-4 py-3 hover:border-fg-muted aria-[current]:border-action aria-[current]:bg-action-subtle"
                  >
                    <span className="type-body-s font-semibold">{t(`home.tripTypes.${k}`)}</span>
                    <span className="font-mono type-caption tabular">
                      {t('home.tripTypes.destinations', { count })}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </Section>

        {home.peak_dates.length ? (
          <Section title={t('home.peaks.title')} lead={t('home.peaks.lead')}>
            <DataTable
              caption={t('home.peaks.caption')}
              rows={home.peak_dates}
              rowKey={(p) => `${p.key}-${p.year}`}
              columns={[
                { key: 'date', header: t('home.peaks.date'), cell: (p) => p.name },
                {
                  key: 'when',
                  header: t('home.peaks.when'),
                  cell: (p) => (
                    <span className="font-mono tabular">{formatRange(p.starts_on, p.ends_on)}</span>
                  ),
                },
                ...(showFree
                  ? [
                      {
                        key: 'free',
                        header: t('home.peaks.free'),
                        numeric: true,
                        cell: (p: PeakDateOut) =>
                          p.free_stays_count === null ? '—' : formatNumber(p.free_stays_count),
                      },
                    ]
                  : []),
              ]}
            />
          </Section>
        ) : null}

        <ul className="grid gap-4 md:grid-cols-3">
          {(['verified', 'beforeDeposit', 'fullPrice'] as const).map((key) => (
            <li
              key={key}
              className="flex flex-col gap-2 rounded-card border border-line bg-panel p-4"
            >
              <h3 className="type-body-s font-semibold">{t(`home.trust.${key}.title`)}</h3>
              <p className="type-body-s text-fg-muted">{t(`home.trust.${key}.text`)}</p>
              {key === 'beforeDeposit' ? (
                <Link
                  href={GUIDE_PATH}
                  className="type-body-s font-semibold text-action hover:underline"
                >
                  {t('home.trust.beforeDeposit.cta')} <span aria-hidden="true">→</span>
                </Link>
              ) : null}
            </li>
          ))}
        </ul>

        <Section id="destinos" title={t('home.regions.title')}>
          <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
            {MACRO_REGIONS.map((region) => {
              const items = listed.filter((d) => d.macro_region === region);
              if (!items.length) return null;
              return (
                <div key={region} className="flex flex-col gap-2">
                  <h3 className="type-eyebrow">{t(`regions.${region}`)}</h3>
                  <ul className="flex flex-col gap-1">
                    {items.map((d) => (
                      <li key={`${d.state}-${d.slug}`}>
                        <Link
                          href={destinationPath(d)}
                          className="inline-flex min-h-8 items-center type-body-s text-action underline"
                        >
                          {d.name}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </Section>

        <section className="flex flex-col items-start justify-between gap-4 rounded-card border border-line bg-panel p-5 md:flex-row md:items-center">
          <div className="flex flex-col gap-1">
            <h2 className="type-title">{t('home.hosts.title')}</h2>
            <p className="type-body-s text-fg-muted">{t('home.hosts.text')}</p>
          </div>
          <Button asChild variant="secondary">
            <Link
              href={HOSTS_PATH}
              data-track="begin_host_signup"
              data-track-location="travel_home"
            >
              {t('home.hosts.cta')}
            </Link>
          </Button>
        </section>
      </div>
    </div>
  );
}
