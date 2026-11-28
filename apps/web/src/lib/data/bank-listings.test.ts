import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  bankCityPath,
  bankListPath,
  parseBankFilters,
  withBankFilters,
} from '@/lib/bank-search-params';
import { cityLabel, formatIsoDate, parseAreaBand, prettyAddress } from '@/lib/bank-format';

import {
  bankMode,
  filterDemo,
  getBankCities,
  getBankListing,
  getBankListings,
} from './bank-listings';

afterEach(() => vi.unstubAllEnvs());

describe('bank listings data source', () => {
  it('is OFF in a production build unless the bank area is live', async () => {
    vi.stubEnv('NODE_ENV', 'production');
    expect(bankMode()).toBe('off');
    expect(await getBankCities()).toBeNull();
    expect(await getBankListings({ state: 'SP', city: 'sao-paulo' })).toBeNull();
    expect(await getBankListing('caixa', '9000000000001')).toBeNull();
  });

  it('reads the fictitious demo in development', async () => {
    vi.stubEnv('NODE_ENV', 'development');
    expect(bankMode()).toBe('demo');
    const cities = await getBankCities();
    expect(cities?.map((c) => c.slug)).toContain('sao-paulo');
    const detail = await getBankListing('caixa', '9000000000001');
    expect(detail?.is_demo).toBe(true);
    expect(detail?.occupancy ?? null).toBeNull();
  });

  it('filters the demo like the API: chip counts ignore the modality filter', () => {
    const all = filterDemo({ state: 'SP', city: 'sao-paulo' });
    expect(all.total).toBe(5);
    const bids = filterDemo({ state: 'SP', city: 'sao-paulo', modality: 'open_bid' });
    expect(bids.total).toBe(2);
    expect(bids.modality_counts).toEqual(all.modality_counts);
    expect(
      filterDemo({ state: 'SP', city: 'sao-paulo', belowRange: true }).items.map(
        (i) => i.external_id,
      ),
    ).toEqual(expect.arrayContaining(['9000000000001', '9000000000002', '9000000000003']));
    expect(
      filterDemo({ state: 'SP', city: 'sao-paulo', fgts: true }).items.map((i) => i.external_id),
    ).toEqual(['9000000000001']);
    expect(filterDemo({ state: 'SP', city: 'sao-paulo', sort: 'date' }).items[0]?.external_id).toBe(
      '9000000000003',
    );
    expect(filterDemo({ state: 'SP', city: 'nada' }).total).toBe(0);
  });
});

describe('/leilao filters in the URL', () => {
  it('round-trips every filter with pt-BR keys', () => {
    const query =
      'uf=sp&cidade=ribeirao-preto&bairro=centro&modalidade=leilao-sfi&tipo=apartamento&ate=500000&financiamento=1&fgts=1&abaixo=1&ordem=menor-preco&pagina=2';
    const filters = parseBankFilters(new URLSearchParams(query));
    expect(filters).toMatchObject({
      state: 'SP',
      city: 'ribeirao-preto',
      neighborhood: 'centro',
      modality: 'auction_sfi',
      propertyType: 'apartment',
      maxPriceCents: 50_000_000,
      financing: true,
      fgts: true,
      belowRange: true,
      sort: 'price',
      page: 2,
    });
    expect(bankListPath(filters)).toBe(`/leilao?${query}`);
  });

  it('defaults to São Paulo and resets the page when a filter changes', () => {
    const filters = parseBankFilters(new URLSearchParams('pagina=3&cidade=<script>'));
    expect(filters.city).toBe('sao-paulo');
    expect(withBankFilters(filters, { fgts: true })).toBe('/leilao?fgts=1');
    expect(bankCityPath('SP', 'sao-paulo', 'vila-mariana')).toBe('/leilao?bairro=vila-mariana');
  });
});

describe('bank formatting', () => {
  it('changes only case and the number marker of the bank address', () => {
    expect(prettyAddress('AVENIDA DOS IPES FICTICIOS, N. 45, APTO 12')).toBe(
      'Avenida dos Ipes Ficticios, 45, apto 12',
    );
    expect(prettyAddress('RUA DOS CEDROS FICTICIOS, N. S/N, LT 4 QD 2')).toBe(
      'Rua dos Cedros Ficticios, s/n, lt 4 qd 2',
    );
    expect(cityLabel('SAO PAULO', 'sao-paulo')).toBe('São Paulo');
    expect(cityLabel('PRESIDENTE PRUDENTE', 'presidente-prudente')).toBe('Presidente Prudente');
  });

  it('formats date-only values without a time zone shift and reads area bands', () => {
    expect(formatIsoDate('2026-11-27')).toBe('27/11/2026');
    expect(parseAreaBand('50-80')).toEqual({ key: 'between', min: 50, max: 80 });
    expect(parseAreaBand('ate-50')).toMatchObject({ key: 'upTo', max: 50 });
    expect(parseAreaBand('120-mais')).toMatchObject({ key: 'from', min: 120 });
  });
});
