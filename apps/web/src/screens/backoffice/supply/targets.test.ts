import { describe, expect, it } from 'vitest';

import type { SupplyTarget } from '@/lib/data/supply';

import {
  formatDecimal,
  priorityParts,
  resumeStatus,
  toPageUrl,
  transactionFromLink,
  yesterdayIso,
} from './targets';

const TARGET = {
  impressions_28d: 2340,
  client_live: 1,
  indexed_live: 0,
  priority_components: {
    impressions_28d: 2340,
    position_weight: 1,
    gap: 0.9167,
    live_total: 1,
    pages: ['/rua/sao-paulo/vila-mariana/rua-joaquim-tavora', 3],
    window_start: '2026-10-31',
    window_end: '2026-11-27',
  },
} as unknown as SupplyTarget;

describe('BO32 helpers', () => {
  it('reads the transaction from our street page links', () => {
    expect(transactionFromLink('casvitta.com.br/imoveis/venda/sao-paulo/moema/rua-x')).toBe('sale');
    expect(transactionFromLink('/imoveis/aluguel/sao-paulo/moema/rua-x/')).toBe('rent');
    expect(transactionFromLink('https://casvitta.com.br/rua/sao-paulo/moema/rua-x')).toBe('both');
    expect(transactionFromLink('casvitta.com.br/bairro/sao-paulo/perdizes')).toBeNull();
    expect(transactionFromLink('/imoveis/venda/sao-paulo/moema')).toBeNull();
  });

  it('gives a pasted link a scheme the API can read', () => {
    expect(toPageUrl(' casvitta.com.br/rua/a/b/c ')).toBe('https://casvitta.com.br/rua/a/b/c');
    expect(toPageUrl('/rua/a/b/c')).toBe('/rua/a/b/c');
    expect(toPageUrl('http://localhost:3000/rua/a/b/c')).toBe('http://localhost:3000/rua/a/b/c');
  });

  it('defaults the export end to yesterday in São Paulo', () => {
    // 01h30 UTC on the 29th is still the 28th in São Paulo: yesterday is the 27th.
    expect(yesterdayIso(new Date('2026-11-29T01:30:00Z'))).toBe('2026-11-27');
    expect(yesterdayIso(new Date('2026-11-29T15:00:00Z'))).toBe('2026-11-28');
  });

  it('formats the priority parts with Brazilian decimals', () => {
    const parts = priorityParts(TARGET);
    expect(parts.pages).toEqual(['/rua/sao-paulo/vila-mariana/rua-joaquim-tavora']);
    expect(formatDecimal(parts.gap, 3)).toBe('0,917');
    expect(formatDecimal(parts.weight, 1)).toBe('1,0');
    expect(formatDecimal(7.4, 1)).toBe('7,4');
  });

  it('resumes to active only with demand above the threshold', () => {
    expect(resumeStatus(TARGET, 300)).toBe('active');
    expect(resumeStatus({ ...TARGET, impressions_28d: 120 }, 300)).toBe('manual');
  });
});
