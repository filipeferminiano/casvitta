import { describe, expect, it } from 'vitest';

import { EVENT_PARAMS } from './analytics-events';
import { personalDataIn, redactUrl } from './analytics-privacy';
import { contentGroupOf } from './content-group';

describe('content_group', () => {
  it.each([
    ['/viajar', 'travel_home'],
    ['/viajar/', 'travel_home'],
    ['/viajar/rs/gramado', 'travel_destination'],
    ['/viajar/sp/ubatuba/hospedagens', 'travel_results'],
    ['/viajar/sp/ubatuba/reveillon', 'travel_peak_dates'],
    ['/viajar/hospedagem/CV-U101', 'stay'],
    ['/viajar/pedido/VP-7K2M', 'trip'],
    ['/viajar/seguranca', 'travel_guide'],
    ['/viajar/investir', 'travel_invest'],
    ['/viajar/investir/rs/gramado', 'travel_invest'],
    ['/viajar/anunciar', 'travel_hosts'],
    ['/viajar/anunciar/cadastro', 'travel_hosts'],
    ['/como-ganhamos-dinheiro', 'how_we_earn'],
  ])('marketplace %s → %s', (path, group) => {
    expect(contentGroupOf('marketplace', path)).toBe(group);
  });

  it('maps the travel section of the broker app and nothing else', () => {
    expect(contentGroupOf('app', '/viagens')).toBe('app_travel');
    expect(contentGroupOf('app', '/app/viagens/pedidos')).toBe('app_travel');
    expect(contentGroupOf('app', '/imoveis/123/temporada')).toBe('app_travel');
    expect(contentGroupOf('app', '/imoveis/123')).toBeUndefined();
    expect(contentGroupOf('marketplace', '/comprar')).toBeUndefined();
    expect(contentGroupOf('landing', '/viajar')).toBeUndefined();
  });
});

describe('analytics privacy', () => {
  it('drops trip dates from page URLs and keeps the rest', () => {
    expect(
      redactUrl('/viajar/rs/gramado/hospedagens?entrada=2027-07-16&saida=2027-07-20&hospedes=3'),
    ).toBe('/viajar/rs/gramado/hospedagens?hospedes=3');
    expect(redactUrl('https://casvitta.com.br/viajar?entrada=2027-01-01#x')).toBe(
      'https://casvitta.com.br/viajar#x',
    );
    expect(redactUrl('/comprar?onde=Vila+Mariana')).toBe('/comprar?onde=Vila+Mariana');
  });

  it.each([
    ['email', 'ana@example.com'],
    ['phone', '(11) 92740-8912'],
    ['phone', '+55 11 92740-8912'],
    ['cpf', '123.456.789-09'],
    ['cnpj', '12.345.678/0001-90'],
    ['document', '26123456789012'],
    ['date', '2027-07-16'],
    ['date', '16/07/2027'],
  ])('flags %s (%s)', (kind, value) => {
    expect(personalDataIn({ param: value }).join()).toContain(kind);
  });

  it('lets the ids and counts the events use pass', () => {
    expect(
      personalDataIn({
        item_id: 'CV-U101',
        search_term: 'gramado',
        peak_date: 'reveillon',
        page_path: '/viajar/rs/gramado/hospedagens?hospedes=3',
        days_ahead: 230,
        value: 1840.5,
        sponsored: true,
      }),
    ).toEqual([]);
  });
});

describe('event registry', () => {
  it('names events and params in GA4 style, without duplicates', () => {
    for (const [event, params] of Object.entries(EVENT_PARAMS)) {
      expect(event).toMatch(/^[a-z][a-z0-9_]{0,39}$/);
      expect(new Set(params).size).toBe(params.length);
      for (const param of params) expect(param).toMatch(/^[a-z][a-z0-9_]{0,39}$/);
    }
  });

  it('never lists the payment events left out of this milestone', () => {
    for (const name of ['add_payment_info', 'purchase', 'refund']) {
      expect(EVENT_PARAMS).not.toHaveProperty(name);
    }
    // begin_checkout is only the plans' Stripe step (Broker OS), never a stay checkout.
    expect(EVENT_PARAMS.begin_checkout).toEqual(['plan']);
  });
});
