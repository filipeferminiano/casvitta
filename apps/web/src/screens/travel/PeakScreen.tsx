import { Breadcrumbs, Callout } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { TrackOnMount } from '@/components/TrackOnMount';
import { destinationPath, resultsPath, type PeakDatePage } from '@/lib/data/travel';
import { travelQueryString } from '@/lib/travel-search-params';

import { StayCardItem } from './StayCardItem';
import { dayMonth } from './travel-format';

/** "2026/27" for Réveillon (the window crosses the year), else "2027". */
export function peakYearLabel(peak: { starts_on: string; ends_on: string; year: number }): string {
  const start = Number(peak.starts_on.slice(0, 4));
  return start === peak.year ? String(peak.year) : `${start}/${String(peak.year).slice(2)}`;
}

/** /viajar/[uf]/[cidade]/[data-forte] (TP2): stays free for the whole peak window. */
export async function PeakScreen({ page }: { page: PeakDatePage }) {
  const t = await getTranslations('travel');
  const d = page.destination;
  const peak = page.peak;
  const query = travelQueryString({
    checkin: peak.starts_on,
    checkout: peak.ends_on,
    guests: 2,
    filters: [],
  });
  return (
    <div className="flex flex-col">
      <TrackOnMount
        event={{
          name: 'view_search_results',
          transaction: 'stay',
          search_term: d.slug,
          results_count: page.items.length,
          verified_count: page.available_count,
          partner_count: 0,
          filters: '',
          peak_date: peak.key,
        }}
      />
      <div className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-8 md:px-8 xl:px-20">
          <Breadcrumbs
            label={t('crumbs.label')}
            renderLink={(href, children) => <Link href={href}>{children}</Link>}
            items={[
              { label: t('crumbs.travel'), href: '/viajar' },
              { label: d.name, href: destinationPath(d) },
              { label: peak.name },
            ]}
          />
          <p className="type-eyebrow">
            {t('peak.eyebrow', { peak: peak.name, year: peakYearLabel(peak) })}
          </p>
          <h1 className="type-display-l text-balance">
            {t('peak.title', { peak: peak.name, name: d.name })}
          </h1>
          <p className="max-w-3xl type-body text-fg-strong">
            {t('peak.lead', {
              count: page.available_count,
              start: dayMonth(peak.starts_on),
              end: dayMonth(peak.ends_on),
            })}
          </p>
        </div>
      </div>
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-8 md:px-8 xl:px-20">
        <Callout>{t('peak.note')}</Callout>
        {page.items.length ? (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {page.items.map((item, i) => (
              <li key={item.card.code}>
                <StayCardItem
                  card={item.card}
                  list="peak_dates"
                  index={i + 1}
                  query={item.availability === 'free_from' ? '' : query}
                  pkg={{ cents: item.package_cents, nights: item.package_nights }}
                  showAvailability
                />
              </li>
            ))}
          </ul>
        ) : (
          <p className="rounded-card border border-dashed border-line-dashed p-5 type-body-s text-fg-muted">
            {t('peak.empty', { name: d.name })}
          </p>
        )}
        <Link
          href={resultsPath(d)}
          className="type-body-s font-semibold text-action hover:underline"
        >
          {t('peak.search', { name: d.name })} <span aria-hidden="true">→</span>
        </Link>
      </div>
    </div>
  );
}
