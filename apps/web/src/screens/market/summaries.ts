/**
 * Data-driven summaries of condominium and street pages: a few plain sentences from the page's
 * own numbers, so each page reads differently and says something specific (SEO Task 4). Only
 * numbers the API already published go in (medians only for priced groups; never a single sale,
 * a month or a unit).
 */
import type { BuildingPage, StreetPage } from '@/lib/data/market';
import { formatBRL } from '@/lib/format';
import { formatChange, formatPriceM2 } from '@/lib/market-format';

type Translate = (key: string, values?: Record<string, string | number>) => string;

/** "Rua Joaquim Távora, 1.240" */
export function buildingAddress(page: BuildingPage): string {
  return `${page.street.name}, ${page.street_number.toLocaleString('pt-BR')}`;
}

/** "na Rua X", "no Largo Y": the street type decides the article. */
export function streetIn(streetName: string): string {
  return /^(Largo|Viaduto)\b/.test(streetName) ? 'no' : 'na';
}

const unsigned = (pct: number | string) => formatChange(Math.abs(Number(pct))).replace('+', '');

export function buildingSummary(page: BuildingPage, t: Translate): string {
  const stats = page.stats;
  const inName = page.neighborhood.in_name ?? page.neighborhood.name;
  const sentences = [
    t('summary.where', {
      named: page.named ? 'true' : 'false',
      name: page.building.name,
      address: buildingAddress(page),
      streetIn: streetIn(page.street.name),
      inName,
      city: page.city.name,
      year: page.construction_year ? String(page.construction_year) : 'none',
    }),
  ];
  if (page.gate.passes && stats?.priced && stats.median_value_cents != null) {
    sentences.push(
      t('summary.sales', {
        sales: page.sales,
        value: formatBRL(stats.median_value_cents),
        priceM2:
          stats.median_price_m2_cents != null ? formatPriceM2(stats.median_price_m2_cents) : 'none',
      }),
    );
    if (stats.median_built_area_m2 != null) {
      sentences.push(t('summary.area', { area: stats.median_built_area_m2 }));
    }
    const vs = page.comparison?.vs_neighborhood_pct;
    if (vs != null && Number(vs) !== 0) {
      sentences.push(
        t('summary.comparison', {
          change: unsigned(vs),
          direction: Number(vs) > 0 ? 'above' : 'below',
          inName,
        }),
      );
    }
  } else if (page.sales > 0) {
    sentences.push(t('summary.salesFew', { sales: page.sales }));
  } else {
    sentences.push(t('summary.none'));
  }
  if (page.last_24m && page.last_24m.sales > 0) {
    sentences.push(t('summary.recent', { sales: page.last_24m.sales }));
  }
  return sentences.join(' ');
}

export function streetSummary(page: StreetPage, t: Translate): string {
  const stats = page.stats;
  const sentences: string[] = [];
  const buildings = page.buildings.length;
  if (buildings > 0) {
    sentences.push(
      t('summary.buildings', {
        buildings,
        inName: page.neighborhood.in_name ?? page.neighborhood.name,
      }),
    );
  }
  if (page.gate.passes && stats?.priced && stats.median_value_cents != null) {
    sentences.push(
      t('summary.sales', {
        sales: page.sales_36m,
        value: formatBRL(stats.median_value_cents),
        priceM2:
          stats.median_price_m2_cents != null ? formatPriceM2(stats.median_price_m2_cents) : 'none',
      }),
    );
    if (stats.median_built_area_m2 != null) {
      sentences.push(t('summary.area', { area: stats.median_built_area_m2 }));
    }
  } else if (page.sales_36m > 0) {
    sentences.push(t('summary.salesFew', { sales: page.sales_36m }));
  }
  if (page.last_12m && page.last_12m.sales > 0) {
    sentences.push(t('summary.recent', { sales: page.last_12m.sales }));
  }
  return sentences.join(' ');
}
