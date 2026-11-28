/** Pure helpers for BO23 · Imóveis de bancos (testable without rendering). */
import type { StaffBankSummary } from '@/lib/data/staff';

type Run = StaffBankSummary['runs'][number];
type Snapshot = StaffBankSummary['snapshots'][number];

export type RunFailure =
  | { kind: 'countJump'; before?: number; after?: number }
  | { kind: 'emptyList' }
  | { kind: 'blocked'; detail: string }
  | { kind: 'formatChanged'; detail: string }
  | { kind: 'unknown'; detail: string };

function numberAt(record: unknown, key: string): number | undefined {
  if (record === null || typeof record !== 'object') return undefined;
  const value = (record as Record<string, unknown>)[key];
  return typeof value === 'number' ? value : undefined;
}

/**
 * Why the daily Caixa run failed. The job stores either the list's refusal reason ("count_jump",
 * "empty_list") or "ExceptionName: message" (CaixaBlocked, CaixaFormatError, anything else).
 */
export function runFailure(run: Run): RunFailure | null {
  if (run.status !== 'failed') return null;
  const error = run.error ?? '';
  if (error === 'count_jump') {
    const list = (run.details as Record<string, unknown>).list;
    return {
      kind: 'countJump',
      before: numberAt(list, 'active_before'),
      after: numberAt(list, 'rows'),
    };
  }
  if (error === 'empty_list') return { kind: 'emptyList' };
  if (error.startsWith('CaixaBlocked')) {
    const http = /HTTP \d{3}/.exec(error)?.[0];
    return { kind: 'blocked', detail: http ?? error.replace(/^CaixaBlocked:\s*/, '') };
  }
  if (error.startsWith('CaixaFormatError')) {
    return { kind: 'formatChanged', detail: error.replace(/^CaixaFormatError:\s*/, '') };
  }
  return { kind: 'unknown', detail: error || '—' };
}

/** Last list that was applied: what the site serves while a newer run fails. */
export function lastAppliedSnapshot(summary: StaffBankSummary): Snapshot | undefined {
  return summary.snapshots.find((s) => s.applied);
}

export function reportNumber(snapshot: Snapshot | undefined, key: string): number | undefined {
  return snapshot ? numberAt(snapshot.report, key) : undefined;
}

/** Detail pages read in a run (details.details). */
export function detailsRead(run: Run | undefined): number | undefined {
  return run ? numberAt(run.details, 'details') : undefined;
}

/** Whole minutes a run took (at least 1), or undefined while it runs. */
export function runMinutes(run: Run): number | undefined {
  if (!run.finished_at) return undefined;
  const ms = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
  return Math.max(1, Math.round(ms / 60_000));
}

/** Calendar date from the API ("2026-11-28") without timezone shifts: "28/11/2026". */
export function formatIsoDay(isoDate: string): string {
  const [year, month, day] = isoDate.split('-');
  return `${day}/${month}/${year}`;
}

/** "2026-11-28" -> "28/11". */
export function formatIsoDayMonth(isoDate: string): string {
  const [, month, day] = isoDate.split('-');
  return `${day}/${month}`;
}
