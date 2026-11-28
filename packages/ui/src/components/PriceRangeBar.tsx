import type { ReactNode } from 'react';

import { cn } from '../lib/cn.ts';

export type PriceRangeBarProps = {
  /** Low and high ends of the range (any unit, e.g. cents). */
  low: number;
  high: number;
  /** The price marked on the bar (▼). */
  price: number;
  /** Text over the marker, e.g. "Preço CAIXA" or "Preço do 2º leilão R$ 362 mil". */
  markerLabel: ReactNode;
  /**
   * Full sentence for screen readers, e.g. "Preço da CAIXA R$ 214 mil; pagaram de R$ 285 mil a
   * R$ 340 mil". The bar itself is decorative.
   */
  label: string;
  size?: 'compact' | 'large';
  className?: string;
};

/** Positions (0–100 %) on a scale that holds the range and the price, with air on both sides. */
export function priceRangePositions(low: number, high: number, price: number) {
  const min = Math.min(low, price);
  const max = Math.max(high, price);
  const span = Math.max(max - min, 1);
  const pad = span * 0.25;
  const start = min - pad;
  const width = span + pad * 2;
  const at = (v: number) => Math.round(((v - start) / width) * 1000) / 10;
  return { low: at(low), high: at(high), price: at(price) };
}

/**
 * A range (what buyers paid for similar properties) with one price marked, e.g. a bank's price
 * against the ITBI estimate. The meaning is always in the text next to it, never in the color.
 */
export function PriceRangeBar({
  low,
  high,
  price,
  markerLabel,
  label,
  size = 'compact',
  className,
}: PriceRangeBarProps) {
  const pos = priceRangePositions(low, high, price);
  const large = size === 'large';
  // Keep the marker label inside the bar's box.
  const labelShift = pos.price < 20 ? '0%' : pos.price > 80 ? '-100%' : '-50%';
  return (
    <div className={cn('flex flex-col', className)}>
      <span className="sr-only">{label}</span>
      <div aria-hidden="true" className={cn('relative', large ? 'h-10' : 'h-8')}>
        <span
          className={cn(
            'absolute top-0 font-mono whitespace-nowrap tabular text-fg-strong',
            large ? 'text-[12px] leading-4' : 'text-[11px] leading-4',
          )}
          style={{ left: `${pos.price}%`, transform: `translateX(${labelShift})` }}
        >
          {markerLabel}
        </span>
        <div
          className={cn(
            'absolute inset-x-0 rounded-pill bg-subtle',
            large ? 'bottom-1 h-2' : 'bottom-1 h-1.5',
          )}
        />
        <div
          className={cn(
            'absolute rounded-pill border border-ink-300 bg-blue-200',
            large ? 'bottom-0.5 h-3' : 'bottom-0.5 h-2.5',
          )}
          style={{ left: `${pos.low}%`, width: `${Math.max(pos.high - pos.low, 1)}%` }}
        />
        <svg
          viewBox="0 0 12 10"
          className={cn(
            'absolute -translate-x-1/2 text-fg',
            large ? 'bottom-1 size-3.5' : 'bottom-0.5 size-3',
          )}
          style={{ left: `${pos.price}%` }}
        >
          <path d="M0 0 H12 L6 10 Z" fill="currentColor" />
        </svg>
      </div>
    </div>
  );
}
