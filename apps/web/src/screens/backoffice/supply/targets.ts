/** Pure helpers for BO32 · Ruas-alvo (testable without rendering). */
import type { SupplyTarget, TargetTransaction } from '@/lib/data/supply';

const TZ = 'America/Sao_Paulo';

/**
 * What the staff pasted, as a URL the API can read: "casvitta.com.br/rua/…" gets a scheme, a path
 * ("/rua/…") is kept as it is.
 */
export function toPageUrl(input: string): string {
  const value = input.trim();
  if (!value || value.startsWith('/') || /^https?:\/\//i.test(value)) return value;
  return `https://${value}`;
}

/** The transaction a street page stands for, read from its link (as the API does). */
export function transactionFromLink(input: string): TargetTransaction | null {
  let path: string;
  try {
    path = new URL(toPageUrl(input), 'https://casvitta.com.br').pathname.toLowerCase();
  } catch {
    return null;
  }
  const parts = path.split('/').filter(Boolean);
  if (parts[0] === 'imoveis' && parts.length === 5) {
    if (parts[1] === 'venda') return 'sale';
    if (parts[1] === 'aluguel') return 'rent';
    return null;
  }
  if ((parts[0] === 'rua' || parts[0] === 'preco-m2') && parts.length === 4) return 'both';
  return null;
}

/** Yesterday in São Paulo as "2026-11-28" (the default end of a Search Console export). */
export function yesterdayIso(now: Date = new Date()): string {
  const day = new Date(now.getTime() - 24 * 60 * 60 * 1000);
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(day);
}

const decimal = (digits: number) =>
  new Intl.NumberFormat('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** 7.4 -> "7,4"; 1 -> "1,0"; 0.9167 -> "0,917". */
export function formatDecimal(value: number, digits: number): string {
  return decimal(digits).format(value);
}

/** Priority parts as stored by the API (priority_components). */
export type PriorityParts = {
  impressions: number;
  weight: number;
  gap: number;
  liveTotal: number;
  pages: string[];
  windowStart?: string;
  windowEnd?: string;
};

function num(value: unknown, fallback = 0): number {
  return typeof value === 'number' ? value : fallback;
}

export function priorityParts(target: SupplyTarget): PriorityParts {
  const c = target.priority_components as Record<string, unknown>;
  return {
    impressions: num(c.impressions_28d, target.impressions_28d),
    weight: num(c.position_weight, 1),
    gap: num(c.gap, 1),
    liveTotal: num(c.live_total, target.client_live + target.indexed_live),
    pages: Array.isArray(c.pages) ? c.pages.filter((p): p is string => typeof p === 'string') : [],
    windowStart: typeof c.window_start === 'string' ? c.window_start : undefined,
    windowEnd: typeof c.window_end === 'string' ? c.window_end : undefined,
  };
}

/** The other status a staff action leads to: pause, or resume (active with demand, else manual). */
export function resumeStatus(target: SupplyTarget, threshold: number): 'active' | 'manual' {
  return target.impressions_28d >= threshold ? 'active' : 'manual';
}
