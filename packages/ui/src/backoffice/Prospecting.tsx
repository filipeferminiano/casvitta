'use client';

import { Bot, Cog, Sparkles, User } from 'lucide-react';
import type { KeyboardEvent, ReactNode } from 'react';

import { cn } from '../lib/cn.ts';

/* Prospecting (BO17 Fila, BO18 Corretor 360). Copy comes in as props; numbers come formatted.
 * Corrections to the mockups (25/11/2026): quadrant pills use no green and no blue. */

export type QuadrantKey = 'close_now' | 'win_attention' | 'self_serve' | 'park';

// ------------------------------------------------------------------ QuadrantPill

/** "Fechar agora" is the attention color; the other three are ink, "Estacionar" dashed. */
export function QuadrantPill({ quadrant, label }: { quadrant: QuadrantKey | null; label: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-pill border px-2 py-0.5 type-caption font-semibold whitespace-nowrap',
        quadrant === 'close_now'
          ? 'border-transparent bg-yellow-50 text-yellow-ink'
          : 'border-transparent bg-ink-100 text-ink-700',
        quadrant === 'park' && 'border-dashed border-ink-300',
        quadrant === null && 'border-dashed border-ink-300 bg-white',
      )}
    >
      {label}
    </span>
  );
}

// ------------------------------------------------------------------ ScorePair

export type ScorePairProps = {
  p: number;
  e: number;
  /** Share of P's weight that had data, 0-1. Shown next to the bars. */
  coverage?: number;
  threshold?: number;
  labels: { p: string; e: string; coverage?: (pct: string) => string; insufficient?: string };
  size?: 'sm' | 'md';
  aside?: ReactNode; // the quadrant pill
};

function Bar({ value, threshold, size }: { value: number; threshold: number; size: 'sm' | 'md' }) {
  return (
    <span
      aria-hidden
      className={cn(
        'relative inline-block rounded-full bg-ink-100',
        size === 'sm' ? 'h-1.5 w-16' : 'h-2 w-44',
      )}
    >
      <span
        className="absolute inset-y-0 left-0 rounded-full bg-ink-700"
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
      <span className="absolute -inset-y-0.5 w-px bg-ink-900" style={{ left: `${threshold}%` }} />
    </span>
  );
}

/** P and E as ink bars with a mark at the threshold, the numbers, and the data coverage. */
export function ScorePair({
  p,
  e,
  coverage,
  threshold = 60,
  labels,
  size = 'sm',
  aside,
}: ScorePairProps) {
  const pct = coverage === undefined ? null : Math.round(coverage * 100);
  const low = coverage !== undefined && coverage < 0.5;
  return (
    <div className="flex items-center gap-3">
      <dl
        className={cn(
          'grid grid-cols-[auto_auto_auto] items-center gap-x-2',
          size === 'sm' ? 'gap-y-1' : 'gap-y-2',
        )}
      >
        {(
          [
            ['p', p],
            ['e', e],
          ] as const
        ).map(([key, value]) => (
          <div key={key} className="contents">
            <dt className="type-caption font-semibold text-fg-muted">
              <abbr title={labels[key]} className="no-underline">
                {key.toUpperCase()}
              </abbr>
            </dt>
            <Bar value={value} threshold={threshold} size={size} />
            <dd
              className={cn(
                'font-mono tabular-nums text-fg-strong',
                size === 'sm' ? 'type-body-s' : 'type-value',
              )}
            >
              {Math.round(value)}
            </dd>
          </div>
        ))}
      </dl>
      {pct !== null && labels.coverage ? (
        <span
          className={cn(
            'rounded-control px-1.5 py-0.5 type-caption whitespace-nowrap',
            low ? 'bg-yellow-50 text-yellow-ink' : 'text-fg-muted',
          )}
        >
          {low && labels.insufficient ? labels.insufficient : labels.coverage(`${pct}%`)}
        </span>
      ) : null}
      {aside}
    </div>
  );
}

// ------------------------------------------------------------------ QuadrantTabs

export type QuadrantTab = { key: string; label: string; count: string };

/** Tabs with counts; the play for the current quadrant sits under them. Arrow keys move. */
export function QuadrantTabs({
  label,
  tabs,
  current,
  onChange,
  play,
  panelId,
}: {
  label: string;
  tabs: QuadrantTab[];
  current: string;
  onChange: (key: string) => void;
  play?: ReactNode;
  panelId: string;
}) {
  const move = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = tabs[(index + step + tabs.length) % tabs.length];
    if (next) {
      onChange(next.key);
      document.getElementById(`quadrant-tab-${next.key}`)?.focus();
    }
  };
  return (
    <div className="flex flex-col gap-2">
      <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map((tab, index) => {
          const selected = tab.key === current;
          return (
            <button
              key={tab.key}
              id={`quadrant-tab-${tab.key}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={panelId}
              tabIndex={selected ? 0 : -1}
              onKeyDown={(event) => move(event, index)}
              onClick={() => onChange(tab.key)}
              className={cn(
                '-mb-px inline-flex min-h-11 items-center gap-2 border-b-2 px-3 type-body-s focus-visible:outline-2 focus-visible:outline-focus',
                selected
                  ? 'border-action font-semibold text-fg-strong'
                  : 'border-transparent text-fg-muted hover:text-fg',
              )}
            >
              {tab.label}
              <span
                className={cn(
                  'rounded-pill px-1.5 font-mono type-caption tabular-nums',
                  selected ? 'bg-action-subtle text-action' : 'bg-ink-100 text-ink-700',
                )}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>
      {play ? <p className="type-body-s text-fg">{play}</p> : null}
    </div>
  );
}

// ------------------------------------------------------------------ WhyHere

/** "Por que está aqui?": the factors that weighed most and the model version. */
export function WhyHere({
  title,
  lines,
  footer,
}: {
  title: ReactNode;
  lines: ReactNode[];
  footer: ReactNode;
}) {
  return (
    <div className="flex max-w-xs flex-col gap-1">
      <p className="font-semibold">{title}</p>
      <ul className="flex flex-col gap-0.5">
        {lines.map((line, i) => (
          <li key={i}>+ {line}</li>
        ))}
      </ul>
      <p className="mt-1 font-mono type-caption opacity-80">{footer}</p>
    </div>
  );
}

// ------------------------------------------------------------------ NeedsYouStrip

export type NeedsYouItem = {
  key: string;
  title: ReactNode;
  detail?: ReactNode;
  action?: { label: string; onClick: () => void };
};

/** What needs a person today, with the yellow marker. */
export function NeedsYouStrip({ label, items }: { label: string; items: NeedsYouItem[] }) {
  if (items.length === 0) return null;
  return (
    <ul aria-label={label} className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      {items.map((item) => (
        <li
          key={item.key}
          className="flex flex-col gap-0.5 rounded-card border border-line border-l-4 border-l-yellow-400 bg-white px-4 py-3"
        >
          <span className="type-body-s font-semibold text-fg-strong">{item.title}</span>
          <span className="type-caption text-fg-muted">
            {item.detail}
            {item.action ? (
              <>
                {item.detail ? ' · ' : null}
                <button
                  type="button"
                  onClick={item.action.onClick}
                  className="font-semibold text-action underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-focus"
                >
                  {item.action.label}
                </button>
              </>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ ActorBadge

export type ActorKind = 'staff' | 'automation' | 'model' | 'claude_mcp' | 'prospect';

/** Who did it: a person, "Automação", "Modelo", or "via Claude" (plus the person). */
export function ActorBadge({
  kind,
  label,
  person,
}: {
  kind: ActorKind;
  label: string;
  person?: string | null;
}) {
  const Icon =
    kind === 'claude_mcp' ? Sparkles : kind === 'automation' ? Cog : kind === 'model' ? Bot : User;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5 type-caption text-fg-muted">
      {kind === 'claude_mcp' ? (
        <span className="inline-flex items-center gap-1 rounded-control bg-accent-subtle px-1.5 py-0.5 font-semibold text-fg-strong">
          <Icon aria-hidden className="size-3" />
          {label}
        </span>
      ) : (
        <span className="inline-flex items-center gap-1">
          <Icon aria-hidden className="size-3" />
          {label}
        </span>
      )}
      {person && kind === 'claude_mcp' ? <span>{person}</span> : null}
    </span>
  );
}

// ------------------------------------------------------------------ ScoreBreakdownTable

export type BreakdownRow = {
  key: string;
  component: ReactNode;
  weight: string;
  measured: ReactNode;
  percentile: string;
  points: string;
};

export function ScoreBreakdownTable({
  caption,
  headers,
  rows,
  totalLabel,
  total,
}: {
  caption: string;
  headers: {
    component: string;
    weight: string;
    measured: string;
    percentile: string;
    points: string;
  };
  rows: BreakdownRow[];
  totalLabel: string;
  total: string;
}) {
  return (
    <div className="overflow-x-auto rounded-card border border-line">
      <table className="w-full border-collapse type-body-s">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-subtle text-left type-caption font-semibold">
          <tr>
            <th scope="col" className="px-3 py-2">
              {headers.component}
            </th>
            <th scope="col" className="px-3 py-2 text-right">
              {headers.weight}
            </th>
            <th scope="col" className="px-3 py-2">
              {headers.measured}
            </th>
            <th scope="col" className="px-3 py-2 text-right">
              {headers.percentile}
            </th>
            <th scope="col" className="px-3 py-2 text-right">
              {headers.points}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} className="border-t border-line">
              <th scope="row" className="px-3 py-2 text-left font-normal">
                {row.component}
              </th>
              <td className="px-3 py-2 text-right font-mono tabular-nums">{row.weight}</td>
              <td className="px-3 py-2">{row.measured}</td>
              <td className="px-3 py-2 text-right font-mono tabular-nums">{row.percentile}</td>
              <td className="px-3 py-2 text-right font-mono tabular-nums">{row.points}</td>
            </tr>
          ))}
          <tr className="border-t-2 border-ink-900 font-semibold">
            <th scope="row" colSpan={4} className="px-3 py-2 text-left">
              {totalLabel}
            </th>
            <td className="px-3 py-2 text-right font-mono tabular-nums">{total}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------ EnrichmentSourceTable

export type EnrichmentRow = {
  key: string;
  source: string;
  field: string;
  value: ReactNode;
  confidence: string; // "0,66" or "—"
  low: boolean; // < 0,70 and not reviewed: yellow
  collectedAt: string;
  actions?: ReactNode;
};

export function EnrichmentSourceTable({
  caption,
  headers,
  rows,
}: {
  caption: string;
  headers: {
    source: string;
    field: string;
    value: string;
    confidence: string;
    collectedAt: string;
  };
  rows: EnrichmentRow[];
}) {
  return (
    <div className="overflow-x-auto rounded-card border border-line">
      <table className="w-full border-collapse type-body-s">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-subtle text-left type-caption font-semibold">
          <tr>
            <th scope="col" className="px-3 py-2">
              {headers.source}
            </th>
            <th scope="col" className="px-3 py-2">
              {headers.field}
            </th>
            <th scope="col" className="px-3 py-2">
              {headers.value}
            </th>
            <th scope="col" className="px-3 py-2 text-right">
              {headers.confidence}
            </th>
            <th scope="col" className="px-3 py-2">
              {headers.collectedAt}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} className={cn('border-t border-line', row.low && 'bg-yellow-50')}>
              <td className="px-3 py-2">{row.source}</td>
              <td className="px-3 py-2">{row.field}</td>
              <td className="px-3 py-2">
                <div className="flex flex-col gap-2">
                  <span>{row.value}</span>
                  {row.actions}
                </div>
              </td>
              <td
                className={cn(
                  'px-3 py-2 text-right font-mono tabular-nums',
                  row.low && 'text-yellow-ink',
                )}
              >
                {row.confidence}
              </td>
              <td className="px-3 py-2 font-mono tabular-nums">{row.collectedAt}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
