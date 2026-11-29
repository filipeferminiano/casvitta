import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { NextIntlClientProvider } from 'next-intl';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import type { PlatformRank, SupplyRun, SupplySource, SupplySourcePage } from '@/lib/data/supply';

import { messages } from '../../../../messages/catalog';

import {
  BudgetPanel,
  DegradedCallout,
  PlatformsPanel,
  RunsTable,
  SourceFiltersBar,
  SourcesTable,
} from './SourcesScreen';

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="pt-BR" messages={messages} timeZone="America/Sao_Paulo">
      {ui}
    </NextIntlClientProvider>,
  );
}

function source(over: Partial<SupplySource> = {}): SupplySource {
  return {
    id: 'src-1',
    domain: 'imobcedro.com.br',
    agency_prospect_id: 'prospect-1',
    agency_name: 'Imobiliária Cedro',
    platform: 'builder-a.com',
    robots_status: 'allowed',
    health: 'ok',
    enabled: true,
    disabled_reason: null,
    has_json_ld: true,
    sitemaps: 2,
    portal_listings: 1234,
    indexed_listings: 0,
    last_probe_at: '2026-11-29T20:10:00Z',
    last_run_at: '2026-11-29T20:10:00Z',
    ...over,
  };
}

const PAGE: SupplySourcePage = {
  items: [
    source(),
    source({
      id: 'src-2',
      domain: 'fechada.com.br',
      agency_prospect_id: null,
      agency_name: null,
      platform: null,
      robots_status: 'disallowed',
      health: 'ok',
      enabled: false,
      disabled_reason: 'pediu para não coletar',
      has_json_ld: false,
      sitemaps: 0,
      portal_listings: 0,
    }),
  ],
  total: 2,
  platforms: [
    { platform: 'builder-a.com', sources: 1 },
    { platform: '(nenhuma)', sources: 1 },
  ],
  statuses: { all: 2, ok: 2, robots: 1, blocked: 0, failing: 0, off: 1 },
};

describe('BO35 · Fontes e execuções', () => {
  it('shows website, agency link, platform, structured data and stock', () => {
    wrap(
      <SourcesTable
        page={PAGE}
        admin={false}
        selectedId={null}
        onSelect={() => {}}
        onSwitch={() => {}}
      />,
    );
    const rows = screen.getAllByRole('row');
    const first = rows[1];
    if (!first) throw new Error('no row');
    expect(within(first).getByRole('link', { name: 'Imobiliária Cedro' })).toHaveAttribute(
      'href',
      '/prospeccao/prospect-1',
    );
    expect(
      within(first).getByRole('link', { name: 'Abrir imobcedro.com.br em nova aba' }),
    ).toHaveAttribute('rel', 'noopener noreferrer');
    expect(within(first).getByText('builder-a.com')).toBeInTheDocument();
    expect(within(first).getByText('Permitido')).toBeInTheDocument();
    expect(within(first).getByText('1.234')).toBeInTheDocument();
    expect(screen.getByText('Sem ficha')).toBeInTheDocument();
    expect(screen.getByText('Bloqueado pelo robots.txt')).toBeInTheDocument();
    // Not Admin: no switches, but the reason a source is off stays visible.
    expect(screen.queryByRole('button', { name: 'Desligar' })).not.toBeInTheDocument();
    expect(screen.getByText('Desligada: pediu para não coletar')).toBeInTheDocument();
  });

  it('gives Admins the switch and opens the detail', async () => {
    const onSwitch = vi.fn();
    const onSelect = vi.fn();
    wrap(
      <SourcesTable page={PAGE} admin selectedId={null} onSelect={onSelect} onSwitch={onSwitch} />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Desligar' }));
    expect(onSwitch).toHaveBeenCalledWith(PAGE.items[0]);
    expect(screen.getByRole('button', { name: 'Ligar' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Ver detalhe de imobcedro.com.br' }));
    expect(onSelect).toHaveBeenCalledWith('src-1');
  });

  it('filters by situation with counts', async () => {
    const onChange = vi.fn();
    wrap(<SourceFiltersBar page={PAGE} filters={{ q: '', offset: 0 }} onChange={onChange} />);
    await userEvent.click(screen.getByRole('button', { name: 'Bloqueado pelo robots.txt (1)' }));
    expect(onChange).toHaveBeenCalledWith({ q: '', offset: 0, status: 'robots' });
  });

  it('lists runs and calls out a degraded one', () => {
    const runs: SupplyRun[] = [
      {
        id: 'r1',
        source: 'agency_site_probe',
        kind: 'discovery',
        operator: 'claude_code',
        status: 'ok',
        error: null,
        started_at: '2026-11-29T20:00:00Z',
        finished_at: '2026-11-29T20:14:00Z',
        pages_fetched: 987,
        pages_skipped_robots: 12,
        stopped_reason: null,
        rows_read: 500,
        rows_created: 480,
        rows_review: 0,
        outcomes: {},
        scope: { sites: 500 },
      },
      {
        id: 'r2',
        source: 'portal_zap',
        kind: 'discovery',
        operator: 'claude_code',
        status: 'degraded',
        error: 'agency_name: 10% contra média de 95%',
        started_at: '2026-11-28T09:12:00Z',
        finished_at: '2026-11-28T09:15:00Z',
        pages_fetched: 3,
        pages_skipped_robots: 0,
        stopped_reason: 'captcha',
        rows_read: 21,
        rows_created: 0,
        rows_review: 0,
        outcomes: {},
        scope: {},
      },
    ];
    wrap(
      <>
        <DegradedCallout runs={runs} />
        <RunsTable runs={runs} />
      </>,
    );
    expect(screen.getByText('Sonda de sites · 500 sites')).toBeInTheDocument();
    expect(screen.getByText('29/11 17h · 17h14')).toBeInTheDocument();
    expect(screen.getByText('CAPTCHA')).toBeInTheDocument();
    expect(screen.getByText('Degradada · nada importado')).toBeInTheDocument();
    expect(screen.getByText(/agency_name: 10% contra média de 95%/)).toBeInTheDocument();
  });

  it('shows the budget and the platform ranking with the parser cut', () => {
    const ranking: PlatformRank[] = [
      {
        platform: 'builder-a.com',
        agencies: 7,
        est_listings: 0,
        share: 0.7,
        cumulative: 0.7,
        build_parser: true,
      },
      {
        platform: '(não detectado)',
        agencies: 3,
        est_listings: 0,
        share: 0.3,
        cumulative: 0.7,
        build_parser: false,
      },
    ];
    wrap(
      <>
        <BudgetPanel
          budget={{
            pages_today: 987,
            daily_cap: 5000,
            recheck_share: 0.4,
            recheck_reserved: 2000,
            per_host_cap: 300,
          }}
        />
        <PlatformsPanel rows={ranking} />
      </>,
    );
    expect(screen.getByText('987 de 5.000 páginas')).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: 'Páginas usadas hoje' })).toHaveAttribute(
      'aria-valuenow',
      '987',
    );
    expect(screen.getByText('2.000 páginas')).toBeInTheDocument();
    expect(screen.getAllByText('Construir')).toHaveLength(1);
  });
});
