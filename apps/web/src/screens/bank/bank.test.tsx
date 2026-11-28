import { render, screen, within } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import messages from '../../../messages/pt-BR.json';
import {
  filterDemo,
  type BankListingDetail,
  type NoEstimateReason,
} from '@/lib/data/bank-listings';
import demo from '@/mocks/bank-listings-demo.json';

import { CardEstimate, DetailEstimate } from './BankEstimate';
import { BankDetailScreen } from './BankDetailScreen';
import { BankListingCard } from './BankListingCard';
import { BankResultsView } from './BankListScreen';
import { EMPTY_BANK_FILTERS } from '@/lib/bank-search-params';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));

const m = messages.bankListings;
const DETAILS = (demo as unknown as { details: Record<string, BankListingDetail> }).details;
const SFI = DETAILS['caixa/9000000000002']!;
const DIRECT = DETAILS['caixa/9000000000001']!;
const REMOVED = DETAILS['caixa/9000000000007']!;
const NOW = new Date('2026-11-16T10:13:00-03:00');

function wrap(ui: ReactNode) {
  return render(
    <NextIntlClientProvider locale="pt-BR" messages={messages} timeZone="America/Sao_Paulo">
      {ui}
    </NextIntlClientProvider>,
  );
}

describe('bank listing card (mockups 62, 64)', () => {
  it('shows both SFI auction prices (variant A)', () => {
    wrap(<BankListingCard listing={SFI} />);
    const card = screen.getByTestId('bank-card');
    expect(within(card).getByText('R$ 820 mil')).toBeInTheDocument();
    expect(within(card).getByText('R$ 610 mil')).toBeInTheDocument();
    expect(within(card).getAllByText(m.card.first).length).toBeGreaterThan(0);
    expect(within(card).getByText(m.card.second)).toBeInTheDocument();
    expect(within(card).getByText('1º leilão 15/12/2026 10h')).toBeInTheDocument();
  });

  it('shows "Em breve" for the 2nd auction before the bank page is read', () => {
    wrap(
      <BankListingCard
        listing={{
          ...SFI,
          min_price_1st_cents: null,
          min_price_2nd_cents: null,
          compared_price_cents: null,
          estimate: null,
          price_vs_estimate: null,
          no_estimate_reason: 'awaiting_detail',
        }}
      />,
    );
    expect(screen.getByText(m.card.soon)).toBeInTheDocument();
    expect(screen.getByText('R$ 820 mil')).toBeInTheDocument(); // list price = 1st minimum
    expect(screen.getByText(new RegExp(m.noEstimate.awaiting_detail))).toBeInTheDocument();
  });

  it('carries the demo badge only on demo records, and never a CRECI or broker', () => {
    const { unmount } = wrap(<BankListingCard listing={DIRECT} />);
    expect(screen.getByText(messages.badges.demo)).toBeInTheDocument();
    expect(screen.queryByText(/CRECI/)).not.toBeInTheDocument();
    unmount();
    wrap(<BankListingCard listing={{ ...DIRECT, is_demo: false }} />);
    expect(screen.queryByText(messages.badges.demo)).not.toBeInTheDocument();
  });

  it('links to the detail page', () => {
    wrap(<BankListingCard listing={DIRECT} />);
    expect(screen.getByRole('link', { name: /Avenida dos Ipes Ficticios, 45/ })).toHaveAttribute(
      'href',
      '/leilao/caixa/9000000000001',
    );
  });
});

describe('estimate block', () => {
  const estimate = DIRECT.estimate!;

  it.each([
    ['below_range', estimate.low_cents - 1_000_000],
    ['within_range', estimate.center_cents],
    ['above_range', estimate.high_cents + 1_000_000],
  ] as const)('%s: factual wording with the sample size', (verdict, price) => {
    wrap(
      <CardEstimate
        listing={{ ...DIRECT, compared_price_cents: price, price_vs_estimate: verdict }}
      />,
    );
    expect(screen.getByText(m.comparison[verdict])).toBeInTheDocument();
    expect(screen.getByText(/a partir de 40 vendas · confiança alta/)).toBeInTheDocument();
    expect(screen.queryByText(/oportunidade|abaixo do mercado|desconto/i)).not.toBeInTheDocument();
  });

  const reasons: NoEstimateReason[] = [
    'not_covered',
    'kind_not_valued',
    'no_area',
    'few_sales',
    'awaiting_detail',
    'unmatched',
  ];
  it.each(reasons)('explains a missing estimate: %s', (reason) => {
    const listing = {
      ...DIRECT,
      estimate: null,
      price_vs_estimate: null,
      no_estimate_reason: reason,
    };
    const { unmount } = wrap(<CardEstimate listing={listing} />);
    expect(screen.getByText(`${m.noEstimate.prefix} ${m.noEstimate[reason]}`)).toBeInTheDocument();
    unmount();
    wrap(<DetailEstimate listing={listing} source={null} citySlug="sao-paulo" />);
    expect(screen.getByText(`${m.noEstimate.prefix} ${m.noEstimate[reason]}`)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Ver preços em Vila Mariana/ })).toHaveAttribute(
      'href',
      '/preco-m2/sao-paulo/vila-mariana',
    );
  });

  it('cards skip "not covered" when the list explains it once', () => {
    const { container } = wrap(
      <CardEstimate
        hideNotCovered
        listing={{
          ...DIRECT,
          estimate: null,
          price_vs_estimate: null,
          no_estimate_reason: 'not_covered',
        }}
      />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('detail shows every label: range, sales, disclaimers, period and source', () => {
    wrap(<DetailEstimate listing={SFI} source={SFI.market_source} citySlug="sao-paulo" />);
    const block = screen.getByTestId('bank-estimate');
    expect(within(block).getByText(m.estimate.badge)).toBeInTheDocument();
    expect(within(block).getByText('Preço do 2º leilão R$ 610 mil')).toBeInTheDocument();
    expect(within(block).getByText('a partir de 40')).toBeInTheDocument();
    expect(within(block).getByText('vendas até ago/2026')).toBeInTheDocument();
    expect(within(block).getByText(m.estimate.notAdviceSfi)).toBeInTheDocument();
    expect(within(block).getByText(m.estimate.source)).toBeInTheDocument();
    expect(within(block).getByText('Atualizado em 28/11/2026')).toBeInTheDocument();
    expect(within(block).getByText('apartamentos de 50 a 80 m² na região')).toBeInTheDocument();
  });
});

describe('bank listing detail (mockups 65, 67)', () => {
  it('says "Não informado" for occupancy and unknown conditions', () => {
    wrap(
      <BankDetailScreen
        now={NOW}
        listing={{ ...DIRECT, accepts_fgts: null, cash_only: null, condo_debt_rule: null }}
      />,
    );
    expect(screen.getByTestId('condition-occupancy')).toHaveTextContent(
      m.detail.conditions.occupancyValue,
    );
    expect(screen.getByTestId('condition-fgts')).toHaveTextContent(m.yesNo.unknown);
    expect(screen.getByTestId('condition-cash')).toHaveTextContent(m.yesNo.unknown);
    expect(screen.getByTestId('condition-condo')).toHaveTextContent(m.yesNo.unknown);
    expect(screen.getByTestId('condition-financing')).toHaveTextContent(m.yesNo.yes);
  });

  it('links only to the bank and states that Casvitta is not the seller', () => {
    wrap(<BankDetailScreen now={NOW} listing={SFI} />);
    const view = screen.getByRole('link', { name: /Ver na CAIXA/ });
    expect(view).toHaveAttribute('href', SFI.detail_url);
    expect(view).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: /Baixar edital/ })).toHaveAttribute(
      'href',
      SFI.edital_url,
    );
    expect(screen.getAllByText(m.notSeller).length).toBeGreaterThan(0);
    expect(screen.queryByText(/CRECI|corretor credenciado/)).not.toBeInTheDocument();
  });

  it('marks the next SFI step and explains the 2nd auction', () => {
    wrap(<BankDetailScreen now={NOW} listing={SFI} />);
    const price = screen.getByTestId('bank-price');
    expect(within(price).getByText(m.detail.next)).toBeInTheDocument();
    expect(within(price).getByText(m.detail.later)).toBeInTheDocument();
    expect(within(price).getByText('R$ 820.000')).toBeInTheDocument();
    expect(within(price).getByText('R$ 610.000')).toBeInTheDocument();
    expect(
      within(price).getByText(
        'Após 15/12, vale o 2º leilão. Não sabemos se houve lance no 1º; confira na CAIXA.',
      ),
    ).toBeInTheDocument();
  });

  it('shows "Em breve" for the 2nd auction price before the page is read', () => {
    wrap(<BankDetailScreen now={NOW} listing={{ ...SFI, min_price_2nd_cents: null }} />);
    expect(screen.getByText(m.detail.secondSoon)).toBeInTheDocument();
    expect(screen.getByText(m.detail.secondSoonHint)).toBeInTheDocument();
  });

  it('keeps a removed listing readable with the actions disabled', () => {
    wrap(<BankDetailScreen now={NOW} listing={REMOVED} />);
    expect(
      screen.getByText('Este imóvel saiu da lista da CAIXA em 27/11/2026.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Ver na CAIXA/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Ver na CAIXA/ })).toBeDisabled();
    expect(screen.getByRole('button', { name: m.detail.actions.alert })).toBeDisabled();
    expect(screen.getByText(m.detail.history.delisted)).toBeInTheDocument();
  });

  it('lists price and modality changes in the history', () => {
    wrap(
      <BankDetailScreen
        now={NOW}
        listing={{
          ...DIRECT,
          history: [
            ...DIRECT.history,
            {
              on: '2026-11-02',
              kind: 'modality_changed',
              before: 'auction_sfi',
              after: 'direct_online',
            },
          ],
        }}
      />,
    );
    expect(screen.getByText('R$ 470.000 → R$ 450.000 em 27/11/2026')).toBeInTheDocument();
    expect(screen.getByText('Leilão SFI → Venda Direta Online em 02/11/2026')).toBeInTheDocument();
  });
});

describe('results states (mockup 64)', () => {
  const page = filterDemo({ state: 'SP', city: 'sao-paulo' });

  it('lists cards with the modality chips and the "como ler" explainer', () => {
    wrap(<BankResultsView filters={EMPTY_BANK_FILTERS} cityName="São Paulo" page={page} />);
    expect(screen.getAllByTestId('bank-card')).toHaveLength(5);
    expect(screen.getByRole('link', { name: /Leilão SFI\s*1/ })).toHaveAttribute(
      'href',
      '/leilao?modalidade=leilao-sfi',
    );
    expect(screen.getByText(m.list.howToRead.title)).toBeInTheDocument();
  });

  it('city outside the price data: one explanation, no bars', () => {
    const ribeirao = filterDemo({ state: 'SP', city: 'ribeirao-preto' });
    wrap(
      <BankResultsView
        filters={{ ...EMPTY_BANK_FILTERS, city: 'ribeirao-preto' }}
        cityName="Ribeirão Preto"
        page={ribeirao}
      />,
    );
    expect(screen.getByText(m.list.noEstimatesCity)).toBeInTheDocument();
    expect(
      screen.queryByText(`${m.noEstimate.prefix} ${m.noEstimate.not_covered}`),
    ).not.toBeInTheDocument();
  });

  it('zero results with filters suggests removing "Aceita financiamento"', () => {
    const none = filterDemo({
      state: 'SP',
      city: 'sao-paulo',
      financing: true,
      propertyType: 'land',
    });
    wrap(
      <BankResultsView
        filters={{ ...EMPTY_BANK_FILTERS, financing: true, propertyType: 'land' }}
        cityName="São Paulo"
        page={none}
      />,
    );
    expect(screen.getByText(m.list.zero.title)).toBeInTheDocument();
    expect(screen.getByText(m.list.zero.financing)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: m.list.zero.clear })).toHaveAttribute(
      'href',
      '/leilao',
    );
  });

  it('city without listings offers the alert', () => {
    wrap(
      <BankResultsView
        filters={{ ...EMPTY_BANK_FILTERS, city: 'bauru' }}
        cityName="Bauru"
        page={filterDemo({ state: 'SP', city: 'bauru' })}
      />,
    );
    expect(
      screen.getByText('A CAIXA não tem imóveis à venda em Bauru com esses filtros hoje'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Criar aviso/ })).toHaveAttribute('href', '#avise-me');
  });
});

describe('analytics (docs/analytics.md)', () => {
  type DL = Window & { dataLayer?: Record<string, unknown>[] };

  it('sends view_bank_listing with ids and kinds only', () => {
    (window as DL).dataLayer = [];
    wrap(<BankDetailScreen now={NOW} listing={DIRECT} />);
    const event = (window as DL).dataLayer?.find((e) => e.event === 'view_bank_listing');
    expect(event).toMatchObject({
      item_id: 'caixa-9000000000001',
      modality: DIRECT.modality,
      currency: 'BRL',
      is_demo: true,
    });
    expect(JSON.stringify(event)).not.toMatch(/Ficticios|Fictícios|address/i);
  });

  it('tags the outbound links and the card link', () => {
    wrap(<BankDetailScreen now={NOW} listing={SFI} />);
    const outbound = document.querySelectorAll('[data-track="bank_outbound_click"]');
    expect([...outbound].map((a) => a.getAttribute('data-track-target'))).toEqual([
      'caixa_page',
      'edital',
    ]);
    wrap(<BankListingCard listing={SFI} trackLocation="neighborhood_module" />);
    const card = document.querySelector('[data-track="select_bank_listing"]');
    expect(card?.getAttribute('data-track-location')).toBe('neighborhood_module');
  });
});
