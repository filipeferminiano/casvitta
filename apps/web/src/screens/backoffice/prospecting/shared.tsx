'use client';

import { QuadrantPill, ScorePair, type QuadrantKey } from '@casvitta/ui/backoffice';
import { useTranslations } from 'next-intl';

/** Shared bits of the prospecting screens (BO17-BO22). */

export const QUEUE_PATH = '/prospeccao';
export const prospectPath = (id: string) => `/prospeccao/${id}`;
export const QUADRANTS: QuadrantKey[] = ['close_now', 'win_attention', 'self_serve', 'park'];

const oneDecimal = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const twoDecimals = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const percent = new Intl.NumberFormat('pt-BR', { style: 'percent', maximumFractionDigits: 0 });

/** "58,2" */
export const formatPriority = (value: number) => oneDecimal.format(value);
/** "0,66" */
export const formatConfidence = (value: number) => twoDecimals.format(value);
/** "65%" */
export const formatShare = (value: number) => percent.format(value);

export function Quadrant({ quadrant }: { quadrant: QuadrantKey | null | undefined }) {
  const t = useTranslations('backoffice.prospecting.common.quadrants');
  return <QuadrantPill quadrant={quadrant ?? null} label={t(quadrant ?? 'none')} />;
}

export function Score({
  p,
  e,
  coverage,
  quadrant,
  size = 'sm',
}: {
  p: number;
  e: number;
  coverage?: number;
  quadrant?: QuadrantKey | null;
  size?: 'sm' | 'md';
}) {
  const t = useTranslations('backoffice.prospecting.common.score');
  return (
    <ScorePair
      p={p}
      e={e}
      coverage={coverage}
      size={size}
      labels={{
        p: t('p'),
        e: t('e'),
        coverage: (pct) => t('coverage', { pct }),
        insufficient: t('insufficient'),
      }}
      aside={quadrant !== undefined ? <Quadrant quadrant={quadrant} /> : undefined}
    />
  );
}

/** The CRECI chip; a dashed "CRECI pendente" until staff confirm the number on CRECI-SP. */
export function CreciBadge({ creci }: { creci: string | null | undefined }) {
  const t = useTranslations('backoffice.prospecting.common');
  if (!creci) {
    return (
      <span
        className="rounded-control border border-dashed border-ink-500 px-1.5 type-caption whitespace-nowrap text-ink-700"
        title={t('creciPendingHelp')}
      >
        {t('creciPending')}
      </span>
    );
  }
  return (
    <span className="rounded-control border border-ink-700 px-1.5 type-code whitespace-nowrap">
      {creci}
    </span>
  );
}

/** Initials for the owner avatar: "Filipe Tavares" -> "FT". */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return (
    (parts[0]?.[0] ?? '') + (parts.length > 1 ? (parts.at(-1)?.[0] ?? '') : '')
  ).toUpperCase();
}
