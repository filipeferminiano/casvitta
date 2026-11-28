'use client';

import { Button, Select } from '@casvitta/ui';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useState } from 'react';

import { formatBRLShort } from '@/lib/format';
import {
  BANK_PRICE_OPTIONS,
  MODALITY_PARAM,
  TYPE_PARAM,
  withBankFilters,
  type BankFilters,
} from '@/lib/bank-search-params';
import type { BankSort } from '@/lib/data/bank-listings';

const ALL = 'all';
const MODALITIES = Object.keys(MODALITY_PARAM) as NonNullable<BankFilters['modality']>[];
const TYPES = (Object.keys(TYPE_PARAM) as NonNullable<BankFilters['propertyType']>[]).filter(
  (t) => t !== 'other',
);
const SORTS: BankSort[] = ['recent', 'price', 'date'];

export type CityOption = { state: string; slug: string; label: string };
export type NeighborhoodOption = { slug: string; name: string };

/**
 * Mockups 62/63: cidade, bairro, modalidade, tipo and valor, applied with "Buscar". Every filter
 * lives in the URL (lib/bank-search-params.ts), so a result page can be shared.
 */
export function BankFilterBar({
  filters,
  cities,
  neighborhoods,
}: {
  filters: BankFilters;
  cities: CityOption[];
  neighborhoods: NeighborhoodOption[];
}) {
  const t = useTranslations('bankListings.list.filters');
  const tModality = useTranslations('bankListings.modality');
  const tType = useTranslations('bankListings.type');
  const router = useRouter();
  const [city, setCity] = useState(`${filters.state}/${filters.city}`);
  const [neighborhood, setNeighborhood] = useState(filters.neighborhood ?? ALL);
  const [modality, setModality] = useState<string>(filters.modality ?? ALL);
  const [type, setType] = useState<string>(filters.propertyType ?? ALL);
  const [price, setPrice] = useState(
    filters.maxPriceCents ? String(filters.maxPriceCents / 100) : ALL,
  );
  const sameCity = city === `${filters.state}/${filters.city}`;
  const cityOptions = cities.some((c) => `${c.state}/${c.slug}` === city)
    ? cities
    : [...cities, { state: filters.state, slug: filters.city, label: filters.city }];

  return (
    <form
      role="search"
      aria-label={t('label')}
      className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-[repeat(5,minmax(0,1fr))_auto] lg:items-end"
      onSubmit={(e) => {
        e.preventDefault();
        const [state, slug] = city.split('/');
        router.push(
          withBankFilters(filters, {
            state: state ?? filters.state,
            city: slug ?? filters.city,
            neighborhood: sameCity && neighborhood !== ALL ? neighborhood : null,
            modality: modality === ALL ? null : (modality as BankFilters['modality']),
            propertyType: type === ALL ? null : (type as BankFilters['propertyType']),
            maxPriceCents: price === ALL ? null : Number(price) * 100,
          }),
        );
      }}
    >
      <Select
        label={t('city')}
        className="col-span-2 md:col-span-1"
        value={city}
        onValueChange={(v) => {
          setCity(v);
          setNeighborhood(ALL);
        }}
        options={cityOptions.map((c) => ({
          value: `${c.state}/${c.slug}`,
          label: `${c.label}, ${c.state}`,
        }))}
      />
      <Select
        label={t('neighborhood')}
        className="col-span-2 md:col-span-1"
        value={sameCity ? neighborhood : ALL}
        disabled={!sameCity || neighborhoods.length === 0}
        onValueChange={setNeighborhood}
        options={[
          { value: ALL, label: t('allNeighborhoods') },
          ...(sameCity ? neighborhoods.map((n) => ({ value: n.slug, label: n.name })) : []),
        ]}
      />
      <Select
        label={t('modality')}
        value={modality}
        onValueChange={setModality}
        options={[
          { value: ALL, label: t('allModalities') },
          ...MODALITIES.map((m) => ({ value: m, label: tModality(m) })),
        ]}
      />
      <Select
        label={t('type')}
        value={type}
        onValueChange={setType}
        options={[
          { value: ALL, label: t('allTypes') },
          ...TYPES.map((k) => ({ value: k, label: tType(k) })),
        ]}
      />
      <Select
        label={t('price')}
        className="col-span-2 md:col-span-1"
        value={price}
        onValueChange={setPrice}
        options={[
          { value: ALL, label: t('anyPrice') },
          ...BANK_PRICE_OPTIONS.map((reais) => ({
            value: String(reais),
            label: t('upTo', { amount: formatBRLShort(reais * 100) }),
          })),
        ]}
      />
      <Button type="submit" className="col-span-2 md:col-span-1">
        {t('submit')}
      </Button>
    </form>
  );
}

/** "Ordenar: Mais recentes / Menor preço / Data do leilão". */
export function BankSortSelect({ filters }: { filters: BankFilters }) {
  const t = useTranslations('bankListings.list');
  const router = useRouter();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor="bank-sort" className="type-body-s text-fg-muted">
        {t('sortLabel')}
      </label>
      <select
        id="bank-sort"
        value={filters.sort}
        onChange={(e) =>
          router.push(withBankFilters(filters, { sort: e.target.value as BankSort }))
        }
        className="h-11 rounded-control border border-line bg-panel px-3 type-body-s font-semibold focus-visible:outline-2 focus-visible:outline-focus"
      >
        {SORTS.map((s) => (
          <option key={s} value={s}>
            {t(`sort.${s}`)}
          </option>
        ))}
      </select>
    </div>
  );
}
