import { fireEvent, render, screen } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import { describe, expect, it, vi } from 'vitest';

import messages from '../../../../messages/pt-BR.prospecting.json';
import type { ScrapeMatch, ScrapeRun } from '@/lib/data/prospecting';

import { ScrapeMatches, ScrapeRuns } from './ScrapeRuns';

const state = vi.hoisted(() => ({
  runs: [] as unknown[],
  matches: [] as unknown[],
  permissions: ['prospecting.view', 'prospecting.review_matches'],
  decide: vi.fn(),
}));
vi.mock('@/lib/data/prospecting', () => ({
  useScrapeRuns: () => ({ data: state.runs }),
  useScrapeMatches: () => ({ data: state.matches }),
  useDecideScrapeMatch: () => ({ mutateAsync: state.decide, isPending: false }),
}));
vi.mock('@/lib/data/staff', () => ({
  useStaffMe: () => ({ data: { permissions: state.permissions } }),
  can: (me: { permissions: string[] } | undefined, permission: string) =>
    me?.permissions.includes(permission) ?? false,
}));

const run: ScrapeRun = {
  id: 'r1',
  source: 'google_maps',
  source_label: 'Google Maps (varredura)',
  tool: 'google-maps-scraper-kit',
  tool_version: 'v2.3.2-0-ge370d0c',
  query: 'imobiliária em São Paulo SP',
  area: 'São Paulo, SP',
  operator: 'claude_code',
  status: 'degraded',
  error: 'phone: 40% contra média de 95%',
  rows_read: 1200,
  rows_created: 0,
  rows_matched: 0,
  rows_review: 0,
  rows_skipped: 0,
  outcomes: {},
  fill_rates: { phone: 0.4, address: 1, category: 1 },
  pending_review: 0,
  started_at: '2026-11-28T15:00:00Z',
  finished_at: '2026-11-28T15:01:00Z',
  file_deleted_at: null,
};

const match: ScrapeMatch = {
  id: 'm1',
  run_id: 'r1',
  name: 'Acácia Imóveis',
  neighborhood: 'Vila Mariana',
  category: 'Imobiliária',
  phone_masked: '(11) 3000-••10',
  website: null,
  candidate_prospect_id: 'p1',
  candidate_name: 'Acacia Imoveis LTDA',
  candidate_neighborhoods: ['Vila Mariana'],
  confidence: 1,
  reason: 'name_neighborhood',
};

function wrap(node: React.ReactNode) {
  return render(
    <NextIntlClientProvider locale="pt-BR" messages={messages} timeZone="America/Sao_Paulo">
      {node}
    </NextIntlClientProvider>,
  );
}

describe('ScrapeRuns', () => {
  it('shows a degraded run and why nothing was imported', () => {
    state.runs = [run];
    wrap(<ScrapeRuns />);
    expect(screen.getByText('Com problema: nada importado')).toBeInTheDocument();
    expect(screen.getByText('phone: 40% contra média de 95%')).toBeInTheDocument();
    expect(screen.getByText('1.200')).toBeInTheDocument();
  });

  it('shows an empty state', () => {
    state.runs = [];
    wrap(<ScrapeRuns />);
    expect(screen.getByText('Nenhuma varredura importada ainda.')).toBeInTheDocument();
  });
});

describe('ScrapeMatches', () => {
  it('lets a reviewer confirm the match', () => {
    state.matches = [match];
    state.permissions = ['prospecting.view', 'prospecting.review_matches'];
    wrap(<ScrapeMatches />);
    expect(screen.getByText('1 empresa para conferir')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Acacia Imoveis LTDA' })).toHaveAttribute(
      'href',
      '/prospeccao/p1',
    );
    fireEvent.click(screen.getByRole('button', { name: 'É a mesma ficha' }));
    expect(state.decide).toHaveBeenCalledWith({ id: 'm1', decision: 'same' });
  });

  it('hides the decisions from read-only staff', () => {
    state.matches = [match];
    state.permissions = ['prospecting.view'];
    wrap(<ScrapeMatches />);
    expect(screen.queryByRole('button', { name: 'É a mesma ficha' })).not.toBeInTheDocument();
    expect(screen.getByText(/só quem revisa enriquecimento decide/)).toBeInTheDocument();
  });

  it('renders nothing when there is nothing to review', () => {
    state.matches = [];
    const { container } = wrap(<ScrapeMatches />);
    expect(container).toBeEmptyDOMElement();
  });
});
