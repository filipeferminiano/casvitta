import { render, screen } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import type { StaffBankListing, StaffBankSummary } from '@/lib/data/staff';

import { messages } from '../../../messages/catalog';

import { HealthStrip, ListingsGrid, PublicStatus } from './BankListingsScreen';

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="pt-BR" messages={messages} timeZone="America/Sao_Paulo">
      {ui}
    </NextIntlClientProvider>,
  );
}

const LIST_REPORT = {
  rows: 21106,
  applied: true,
  reason: null,
  listed: 412,
  relisted: 3,
  price_changed: 1204,
  modality_changed: 10,
  delisted: 388,
  skipped_personal: 0,
  skipped_lines: 0,
  active_before: 21082,
};

function summary(over: Partial<StaffBankSummary> = {}): StaffBankSummary {
  return {
    public_enabled: false,
    active: 21106,
    delisted: 9870,
    by_modality: [],
    by_state: [],
    match_levels: [],
    confidence: [],
    details_read: 300,
    snapshots: [
      {
        snapshot_on: '2026-11-28',
        generated_on: '2026-11-28',
        rows: 21106,
        applied: true,
        report: LIST_REPORT,
      },
    ],
    runs: [
      {
        status: 'succeeded',
        // 06h12 in São Paulo, 4 minutes.
        started_at: '2026-11-28T09:12:00Z',
        finished_at: '2026-11-28T09:16:00Z',
        error: null,
        details: { list: LIST_REPORT, located: 400, details: 300, valued: 280 },
      },
    ],
    ...over,
  };
}

function failedRun(error: string, list: Record<string, unknown> = LIST_REPORT) {
  return summary({
    runs: [
      {
        status: 'failed',
        started_at: '2026-11-28T09:12:00Z',
        finished_at: '2026-11-28T09:13:00Z',
        error,
        details: { list, located: 0, details: 0, valued: 0 },
      },
    ],
  });
}

describe('BO23 health strip', () => {
  it('shows a successful run with the list numbers', () => {
    wrap(<HealthStrip summary={summary()} />);
    expect(screen.getByText('Sucesso')).toBeInTheDocument();
    expect(screen.getByText('28/11/2026 6h12 · 4 min')).toBeInTheDocument();
    expect(screen.getByText('28/11/2026')).toBeInTheDocument();
    expect(screen.getByText('21.106')).toBeInTheDocument();
    expect(screen.getByText('412 · 388')).toBeInTheDocument();
    expect(screen.getByText('1.204')).toBeInTheDocument();
    expect(screen.getByText('300')).toBeInTheDocument();
    expect(screen.queryByText('Última execução falhou')).not.toBeInTheDocument();
  });

  it('explains a list that shrank too much (count_jump)', () => {
    wrap(
      <HealthStrip
        summary={failedRun('count_jump', { ...LIST_REPORT, rows: 9870, applied: false })}
      />,
    );
    expect(screen.getByText('Falhou')).toBeInTheDocument();
    expect(screen.getByText('Última execução falhou')).toBeInTheDocument();
    expect(
      screen.getByText(/Lista encolheu demais \(count_jump\): 21\.082 → 9\.870 linhas\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/a lista anterior continua valendo/)).toBeInTheDocument();
  });

  it('says the bank blocked us, with the HTTP status', () => {
    wrap(<HealthStrip summary={failedRun('CaixaBlocked: list: HTTP 403')} />);
    expect(
      screen.getByText(/Bloqueado pela CAIXA \(HTTP 403\)\. Não tentamos contornar\./),
    ).toBeInTheDocument();
  });

  it('says the format changed, with the parser detail', () => {
    wrap(<HealthStrip summary={failedRun('CaixaFormatError: unexpected header: [x]')} />);
    expect(screen.getByText(/Formato mudou: unexpected header: \[x\]\./)).toBeInTheDocument();
  });

  it('tells when the job never ran', () => {
    wrap(<HealthStrip summary={summary({ runs: [], snapshots: [] })} />);
    expect(screen.getByText('Ainda não rodou.')).toBeInTheDocument();
    expect(screen.queryByText('Última execução')).not.toBeInTheDocument();
  });
});

describe('BO23 public pages line', () => {
  it('reads off while BANK_LISTINGS_PUBLIC is false', () => {
    wrap(<PublicStatus enabled={false} />);
    expect(screen.getByText('desligadas')).toBeInTheDocument();
    expect(screen.getByText('Desligadas')).toBeInTheDocument();
  });

  it('reads on when switched on', () => {
    wrap(<PublicStatus enabled />);
    expect(screen.getByText('ligadas')).toBeInTheDocument();
    expect(screen.getByText('Ligadas')).toBeInTheDocument();
  });
});

const ROW: StaffBankListing = {
  id: '00000000-0000-0000-0000-000000000001',
  source: 'caixa',
  external_id: '1444400002',
  status: 'active',
  modality: 'auction_sfi',
  property_type: 'apartment',
  state: 'SP',
  city_name: 'São Paulo',
  neighborhood_raw: 'VILA MARIANA',
  address: 'RUA DOMINGOS DE MORAIS, 100',
  match_level: 'building',
  neighborhood: { slug: 'vila-mariana', name: 'Vila Mariana' },
  list_price_cents: 45_200_000,
  min_price_2nd_cents: 36_160_000,
  appraisal_cents: 50_000_000,
  estimate_center_cents: 41_500_000,
  estimate_confidence: 'media',
  estimate_comparables: 24,
  area_suspect: false,
  detail_fetched_at: '2026-11-28T08:40:00Z',
  last_seen_on: '2026-11-28',
  is_demo: true,
};

describe('BO23 listings table', () => {
  it('renders the estimate, the suspect-area flag and the demo badge', () => {
    wrap(
      <ListingsGrid
        rows={[
          ROW,
          {
            ...ROW,
            id: '00000000-0000-0000-0000-000000000002',
            external_id: '1444400007',
            min_price_2nd_cents: null,
            estimate_center_cents: null,
            estimate_confidence: 'baixa',
            area_suspect: true,
            detail_fetched_at: null,
            status: 'delisted',
            is_demo: false,
          },
        ]}
      />,
    );
    expect(screen.getByText('R$ 415.000 · média')).toBeInTheDocument();
    expect(screen.getAllByText('R$ 452.000')).toHaveLength(2);
    expect(screen.getByText('R$ 361.600')).toBeInTheDocument();
    expect(screen.getByText('28/11 5h40')).toBeInTheDocument();
    expect(screen.getByText('sem (baixa)')).toBeInTheDocument();
    expect(screen.getByText('Área suspeita')).toBeInTheDocument();
    expect(screen.getByText('não lida')).toBeInTheDocument();
    expect(screen.getByText('removido · visto 28/11')).toBeInTheDocument();
    expect(screen.getAllByText('Demonstrativo')).toHaveLength(1);
  });
});
