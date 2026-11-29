import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { NextIntlClientProvider } from 'next-intl';
import type { ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type * as Staff from '@/lib/data/staff';
import type { StaffMe } from '@/lib/data/staff';
import type * as Supply from '@/lib/data/supply';
import type { DemandStatus, SupplyTarget, SupplyTargetPage } from '@/lib/data/supply';
import { StaffApiError } from '@/lib/staff-api';

import { messages } from '../../../../messages/catalog';

const addTarget = vi.fn();
const addState: { error: unknown } = { error: null };
const me = vi.fn<() => Partial<StaffMe> | undefined>();
vi.mock('@/lib/data/supply', async (original) => ({
  ...(await original<typeof Supply>()),
  useTargetHistory: () => ({
    isPending: false,
    data: [
      {
        occurred_at: '2026-11-14T09:20:00Z',
        action: 'supply.target_status_changed',
        actor_name: 'Filipe',
        reason: 'voltou a ter demanda',
        before: 'paused',
        after: 'active',
      },
    ],
  }),
  useAddTarget: () => ({ mutateAsync: addTarget, isPending: false, error: addState.error }),
  useSupplyTargets: () => ({ isPending: false, isError: false, data: PAGE }),
  useSupplyDemand: () => ({ isPending: false, isError: false, data: DEMAND }),
  useRecomputeTargets: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));
vi.mock('@/lib/data/staff', async (original) => ({
  ...(await original<typeof Staff>()),
  useStaffMe: () => ({ data: me() }),
}));

const { AddTargetDialog, DataLine, EmptyTargets, TargetDetail, TargetStreetsScreen, TargetsTable } =
  await import('./TargetStreetsScreen');

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="pt-BR" messages={messages} timeZone="America/Sao_Paulo">
      {ui}
    </NextIntlClientProvider>,
  );
}

function target(over: Partial<SupplyTarget> = {}): SupplyTarget {
  return {
    id: 'a1b2c3d4-0000-0000-0000-000000000001',
    street_id: 's1',
    street_name: 'Rua Joaquim Távora',
    street_slug: 'rua-joaquim-tavora',
    neighborhood_name: 'Vila Mariana',
    neighborhood_slug: 'vila-mariana',
    city_slug: 'sao-paulo',
    transaction: 'sale',
    status: 'active',
    reason: '2340 impressões em 28 dias (mínimo 300)',
    impressions_28d: 2340,
    clicks_28d: 61,
    avg_position: 7.4,
    client_live: 1,
    indexed_live: 0,
    priority: 2145,
    priority_components: {
      impressions_28d: 2340,
      position_weight: 1,
      gap: 0.9167,
      live_total: 1,
      pages: [
        '/imoveis/venda/sao-paulo/vila-mariana/rua-joaquim-tavora',
        '/rua/sao-paulo/vila-mariana/rua-joaquim-tavora',
      ],
      window_start: '2026-10-31',
      window_end: '2026-11-27',
    },
    gap: true,
    computed_at: '2026-11-28T09:20:00Z',
    ...over,
  };
}

const PAGE: SupplyTargetPage = {
  items: [
    target(),
    target({
      id: 'b2',
      street_name: 'Rua Domingos de Morais',
      impressions_28d: 1980,
      client_live: 3,
      gap: false,
      priority: 1485,
    }),
  ],
  total: 2,
  threshold: 300,
  listings_per_street: 12,
  window_end: '2026-11-27',
};

const DEMAND: DemandStatus = {
  gsc_enabled: false,
  newest_api_day: null,
  newest_csv_day: '2026-11-28',
  page_rows: 312,
  query_rows: 0,
};

beforeEach(() => {
  addTarget.mockReset();
  me.mockReturnValue({ permissions: ['supply.view', 'supply.manage'], modules: ['supply'] });
});

describe('BO32 · Ruas-alvo', () => {
  it('lists streets with pt-BR numbers and marks only real gaps', async () => {
    const onSelect = vi.fn();
    wrap(<TargetsTable page={PAGE} selectedId={null} onSelect={onSelect} />);
    const rows = screen.getAllByRole('row');
    const row = (i: number) => {
      const found = rows[i];
      if (!found) throw new Error(`no row ${i}`);
      return found;
    };
    expect(within(row(1)).getByText('2.340')).toBeInTheDocument();
    expect(within(row(1)).getByText('7,4')).toBeInTheDocument();
    expect(within(row(1)).getByText('2.145')).toBeInTheDocument();
    expect(within(row(1)).getByText('Lacuna')).toBeInTheDocument();
    expect(within(row(2)).queryByText('Lacuna')).not.toBeInTheDocument();

    await userEvent.click(
      screen.getByRole('button', { name: 'Ver detalhe de Rua Joaquim Távora · venda' }),
    );
    expect(onSelect).toHaveBeenCalledWith(PAGE.items[0]?.id);
  });

  it('says where the data comes from', () => {
    wrap(<DataLine page={PAGE} demand={DEMAND} />);
    expect(screen.getByText('27/11/2026')).toBeInTheDocument();
    expect(screen.getByText('Usando o CSV enviado em 28/11/2026')).toBeInTheDocument();
  });

  it('says the threshold in the singular when it is 1 impression', () => {
    wrap(<DataLine page={{ ...PAGE, threshold: 1 }} demand={DEMAND} />);
    expect(screen.getByText('1 impressão')).toBeInTheDocument();
  });

  it('breaks the priority down and shows the status history', () => {
    wrap(
      <TargetDetail target={target()} page={PAGE} manage onClose={() => {}} onStatus={() => {}} />,
    );
    expect(screen.getByText('Lacuna de oferta (1 de 12 imóveis no ar)')).toBeInTheDocument();
    expect(screen.getByText('0,917')).toBeInTheDocument();
    expect(screen.getByText('Peso da posição (média 7,4)')).toBeInTheDocument();
    expect(screen.getByText('Páginas que somaram (2 de até 20)')).toBeInTheDocument();
    expect(screen.getByText('Ativa · Filipe')).toBeInTheDocument();
    expect(screen.getByText('Motivo: voltou a ter demanda')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pausar' })).toBeInTheDocument();
  });

  it('hides staff actions from read-only profiles', () => {
    wrap(
      <TargetDetail
        target={target({ status: 'paused' })}
        page={PAGE}
        manage={false}
        onClose={() => {}}
        onStatus={() => {}}
      />,
    );
    expect(screen.queryByRole('button', { name: 'Retomar' })).not.toBeInTheDocument();
  });

  it('explains how to start when there is no Search Console data', async () => {
    const onUpload = vi.fn();
    wrap(
      <EmptyTargets
        filters={{ gap: false }}
        demand={{ ...DEMAND, page_rows: 0 }}
        threshold={300}
        manage
        onUpload={onUpload}
      />,
    );
    expect(screen.getByText('Ainda não há dados do Search Console')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Enviar CSV do Search Console' }));
    expect(onUpload).toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Como conectar' }));
    expect(screen.getByText(/GSC_ENABLED/)).toBeInTheDocument();
  });

  it('shows the gap-only empty state', () => {
    wrap(
      <EmptyTargets
        filters={{ gap: true }}
        demand={DEMAND}
        threshold={300}
        manage
        onUpload={() => {}}
      />,
    );
    expect(screen.getByText('Nenhuma rua com lacuna')).toBeInTheDocument();
  });

  it('reads the transaction from the pasted link and sends it', async () => {
    addTarget.mockResolvedValue({ id: 'x', status: 'manual' });
    const onDone = vi.fn();
    wrap(<AddTargetDialog onClose={() => {}} onDone={onDone} />);
    await userEvent.type(
      screen.getByLabelText('Link da página de rua da Casvitta'),
      'casvitta.com.br/imoveis/aluguel/sao-paulo/perdizes/rua-apinajes',
    );
    expect(screen.getByRole('radio', { name: 'Aluguel' })).toBeChecked();
    await userEvent.type(screen.getByLabelText('Motivo'), 'Pedido do comercial');
    await userEvent.click(screen.getByRole('button', { name: 'Adicionar' }));
    expect(addTarget).toHaveBeenCalledWith({
      pageUrl: 'https://casvitta.com.br/imoveis/aluguel/sao-paulo/perdizes/rua-apinajes',
      transaction: 'rent',
      reason: 'Pedido do comercial',
    });
    expect(onDone).toHaveBeenCalledWith('rua-apinajes entrou nas ruas-alvo como Manual.');
  });

  it('shows the API message when the link is not a street page', () => {
    addState.error = new StaffApiError(
      'supply_target_page_unknown',
      'Não encontramos uma rua nesse endereço.',
      422,
    );
    wrap(<AddTargetDialog onClose={() => {}} onDone={() => {}} />);
    expect(screen.getByText('Não encontramos uma rua nesse endereço.')).toBeInTheDocument();
    addState.error = null;
  });

  it('shows "Sem acesso" to profiles without supply.view', () => {
    me.mockReturnValue({ permissions: ['billing.manage'], modules: ['supply'] });
    wrap(<TargetStreetsScreen />);
    expect(screen.getByText('Sem acesso')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('shows the actions only to profiles that manage supply', () => {
    me.mockReturnValue({ permissions: ['supply.view'], modules: ['supply'] });
    wrap(<TargetStreetsScreen />);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Adicionar rua' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Recalcular agora' })).not.toBeInTheDocument();
  });
});
