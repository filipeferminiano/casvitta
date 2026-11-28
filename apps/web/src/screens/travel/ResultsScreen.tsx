import { Breadcrumbs, filterChipClass } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { TrackOnMount } from '@/components/TrackOnMount';
import {
  destinationPath,
  resultsPath,
  stayPath,
  type StayResults,
  type TravelHome,
} from '@/lib/data/travel';
import {
  filterKeys,
  HOST_KIND_PARAMS,
  travelQueryString,
  type HostKindParam,
  type TravelFilter,
  type TravelQuery,
} from '@/lib/travel-search-params';

import { StayCardItem } from './StayCardItem';
import { StayMap } from './StayMap';
import { dayMonth, fullDate, money } from './travel-format';
import { TravelSearch } from './TravelSearch';

const TOGGLES: TravelFilter[] = ['house_chalet', 'fireplace', 'pet', 'breakfast', 'beachfront'];
const TOGGLE_LABEL: Record<TravelFilter, string> = {
  house_chalet: 'houseChalet',
  fireplace: 'fireplace',
  pet: 'pet',
  breakfast: 'breakfast',
  beachfront: 'beachfront',
};
/** "Preço total até": ceilings in reais, only with dates (the total needs them). */
const CEILINGS = [1500, 2500, 3500, 5000, 8000];

/** /viajar/[uf]/[cidade]/hospedagens (VG4, AF1 without partners until TR-D1). */
export async function ResultsScreen({
  results,
  query,
  home,
  today,
}: {
  results: StayResults;
  query: TravelQuery;
  home: TravelHome | null;
  today: string;
}) {
  const t = await getTranslations('travel');
  const d = results.destination;
  const base = resultsPath(d);
  const href = (patch: Partial<TravelQuery>) =>
    `${base}${travelQueryString({ ...query, ...patch })}`;
  const toggle = (f: TravelFilter) =>
    href({
      filters: query.filters.includes(f)
        ? query.filters.filter((x) => x !== f)
        : [...query.filters, f],
    });
  const dates = Boolean(results.checkin && results.checkout);
  const nights = results.items[0]?.quote?.nights ?? 0;
  const stayQuery = travelQueryString({
    checkin: query.checkin,
    checkout: query.checkout,
    guests: query.guests,
    filters: [],
  });
  const pins = results.items
    .filter((c) => c.latitude !== null && c.longitude !== null)
    .map((c) => ({
      id: c.code,
      lat: c.latitude!,
      lng: c.longitude!,
      label: c.title,
      href: `${stayPath(c.code)}${stayQuery}`,
    }));
  const anyFilter = query.filters.length || query.region || query.maxTotalReais || query.hostKind;

  return (
    <div className="flex flex-col">
      <TrackOnMount
        event={{
          name: 'view_search_results',
          transaction: 'stay',
          search_term: d.slug,
          results_count: results.results_count,
          verified_count: results.verified_count,
          partner_count: 0,
          filters: filterKeys(query),
          peak_date: '',
        }}
      />
      <div className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-6 md:px-8 xl:px-20">
          <Breadcrumbs
            label={t('crumbs.label')}
            renderLink={(h, children) => <Link href={h}>{children}</Link>}
            items={[
              { label: t('crumbs.travel'), href: '/viajar' },
              { label: d.name, href: destinationPath(d) },
              { label: t('crumbs.results') },
            ]}
          />
          <h1 className="sr-only">{t('results.title', { name: d.name })}</h1>
          <TravelSearch
            destinations={home?.destinations ?? [{ state: d.state, slug: d.slug, name: d.name }]}
            today={today}
            location="results"
            defaultValue={{
              query: `${d.name}, ${d.state}`,
              checkin: query.checkin,
              checkout: query.checkout,
              guests: query.guests,
            }}
            className="border border-line"
          />
          <nav aria-label={t('results.filters.label')} className="flex flex-wrap gap-2">
            {dates ? (
              <details className="relative">
                <summary
                  className={`${filterChipClass(Boolean(query.maxTotalReais))} cursor-pointer list-none`}
                >
                  {t('results.filters.maxTotal', {
                    price: money((query.maxTotalReais ?? CEILINGS[2]!) * 100),
                  })}
                </summary>
                <ul className="absolute z-10 mt-1 flex flex-col rounded-card border border-line bg-panel p-2 shadow-[0_8px_24px_rgba(15,30,61,.08)]">
                  {CEILINGS.map((c) => (
                    <li key={c}>
                      <Link
                        href={href({ maxTotalReais: query.maxTotalReais === c ? null : c })}
                        aria-current={query.maxTotalReais === c ? 'true' : undefined}
                        className="flex min-h-11 items-center px-2 font-mono type-body-s whitespace-nowrap hover:bg-subtle aria-[current]:font-semibold"
                      >
                        {money(c * 100)}
                      </Link>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
            {TOGGLES.map((f) => (
              <Link
                key={f}
                href={toggle(f)}
                aria-pressed={query.filters.includes(f)}
                className={filterChipClass(query.filters.includes(f))}
              >
                {t(`results.filters.${TOGGLE_LABEL[f]}`)}
              </Link>
            ))}
            <Link
              href={href({ hostKind: null })}
              aria-pressed={!query.hostKind}
              className={filterChipClass(!query.hostKind)}
            >
              {t('results.filters.allHosts')}
            </Link>
            {(Object.keys(HOST_KIND_PARAMS) as HostKindParam[]).map((k) => (
              <Link
                key={k}
                href={href({ hostKind: query.hostKind === k ? null : k })}
                aria-pressed={query.hostKind === k}
                className={filterChipClass(query.hostKind === k)}
              >
                {t(`results.filters.hostKinds.${HOST_KIND_PARAMS[k]}`)}
              </Link>
            ))}
            {anyFilter ? (
              <Link
                href={href({ filters: [], region: null, maxTotalReais: null, hostKind: null })}
                className="inline-flex min-h-9 items-center px-2 type-body-s text-action underline"
              >
                {t('results.filters.clear')}
              </Link>
            ) : null}
          </nav>
        </div>
      </div>

      <div className="mx-auto grid w-full max-w-7xl gap-6 px-4 py-8 md:px-8 lg:grid-cols-[minmax(0,1fr)_300px] xl:px-20">
        <div className="flex min-w-0 flex-col gap-4">
          <p className="type-body-s" role="status">
            <strong>{t('results.count', { count: results.results_count })}</strong>{' '}
            {dates
              ? t('results.free', {
                  start: dayMonth(results.checkin!),
                  end: fullDate(results.checkout!).slice(0, 5),
                  nights,
                })
              : t('results.noDates')}
          </p>
          <p className="rounded-card border border-line bg-panel px-4 py-3 type-caption text-fg">
            {t('results.relevance')}
          </p>
          {results.items.length ? (
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {results.items.map((card, i) => (
                <li key={card.code}>
                  <StayCardItem card={card} list="results" index={i + 1} query={stayQuery} />
                </li>
              ))}
            </ul>
          ) : dates ? (
            <section className="flex flex-col gap-3 rounded-card border border-line bg-panel p-5">
              <h2 className="type-title">{t('results.zero.title')}</h2>
              <p className="type-body-s text-fg-muted">{t('results.zero.text')}</p>
              {results.alternatives.length ? (
                <div className="flex flex-col gap-2">
                  <h3 className="type-body-s font-semibold">{t('results.zero.alternatives')}</h3>
                  <ul className="flex flex-wrap gap-2">
                    {results.alternatives.map((a) => (
                      <li key={a.checkin}>
                        <Link
                          href={href({ checkin: a.checkin, checkout: a.checkout })}
                          className={filterChipClass(false)}
                        >
                          {t('results.zero.alternative', {
                            start: dayMonth(a.checkin),
                            end: dayMonth(a.checkout),
                            count: a.available_count,
                          })}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>
          ) : (
            <p className="rounded-card border border-dashed border-line-dashed p-5 type-body-s text-fg-muted">
              {t('results.zero.filters')}
            </p>
          )}
        </div>
        {pins.length ? (
          <aside className="hidden lg:block">
            <StayMap label={t('results.map')} caption={t('results.mapCaption')} pins={pins} />
          </aside>
        ) : null}
      </div>
    </div>
  );
}
