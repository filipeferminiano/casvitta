'use client';

import { Button, Callout, Chip, DataTable, Panel } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useState } from 'react';

import {
  useDecideScrapeMatch,
  useScrapeMatches,
  useScrapeRuns,
  type ScrapeMatch,
  type ScrapeMatchDecision,
  type ScrapeRun,
} from '@/lib/data/prospecting';
import { can, useStaffMe } from '@/lib/data/staff';
import { formatNumber } from '@/lib/format';
import { StaffApiError } from '@/lib/staff-api';

import { formatDayTime } from '../format';
import { formatShare, prospectPath } from './shared';

/**
 * BO21 · Varreduras: crawl runs imported into the base (CLAUDE.md §8.5) and the rows whose match
 * staff confirm. No mockup yet: built from BO21's History and DuplicateCompare patterns.
 */

const TONES: Record<ScrapeRun['status'], 'neutral' | 'success' | 'attention' | 'danger'> = {
  running: 'neutral',
  ok: 'success',
  degraded: 'attention',
  failed: 'danger',
};

export function ScrapeRuns() {
  const t = useTranslations('backoffice.prospecting.import.scrapes');
  const runs = useScrapeRuns().data ?? [];
  return (
    <Panel title={t('title')}>
      <p className="mb-4 type-body-s text-fg-muted">{t('description')}</p>
      <DataTable
        caption={t('caption')}
        rows={runs}
        rowKey={(run) => run.id}
        empty={<p className="type-body-s text-fg-muted">{t('empty')}</p>}
        columns={[
          { key: 'when', header: t('when'), cell: (run) => formatDayTime(run.started_at) },
          {
            key: 'source',
            header: t('source'),
            cell: (run) => (
              <span className="flex flex-col">
                <span>{run.source_label}</span>
                <span className="type-caption text-fg-muted">{run.query ?? run.area ?? '—'}</span>
              </span>
            ),
          },
          {
            key: 'read',
            header: t('read'),
            numeric: true,
            cell: (run) => formatNumber(run.rows_read),
          },
          {
            key: 'created',
            header: t('created'),
            numeric: true,
            cell: (run) => formatNumber(run.rows_created),
          },
          {
            key: 'matched',
            header: t('matched'),
            numeric: true,
            cell: (run) => formatNumber(run.rows_matched),
          },
          {
            key: 'review',
            header: t('review'),
            numeric: true,
            cell: (run) => formatNumber(run.pending_review),
          },
          {
            key: 'skipped',
            header: t('skipped'),
            numeric: true,
            cell: (run) => formatNumber(run.rows_skipped),
          },
          {
            key: 'status',
            header: t('status'),
            cell: (run) => (
              <span className="flex flex-col items-start gap-1">
                <Chip tone={TONES[run.status]}>{t(`statuses.${run.status}`)}</Chip>
                {run.error ? <span className="type-caption text-fg-muted">{run.error}</span> : null}
              </span>
            ),
          },
        ]}
      />
    </Panel>
  );
}

export function ScrapeMatches() {
  const t = useTranslations('backoffice.prospecting.import.scrapeMatches');
  const me = useStaffMe().data;
  const canReview = can(me, 'prospecting.review_matches');
  const matches = useScrapeMatches().data ?? [];
  if (matches.length === 0) return null;
  return (
    <Panel title={t('title', { count: matches.length })}>
      <p className="mb-2 type-body-s text-fg-muted">{t('description')}</p>
      {!canReview ? <Callout tone="info">{t('readOnly')}</Callout> : null}
      <ul className="flex flex-col divide-y divide-border">
        {matches.map((match) => (
          <MatchRow key={match.id} match={match} canReview={canReview} />
        ))}
      </ul>
    </Panel>
  );
}

function MatchRow({ match, canReview }: { match: ScrapeMatch; canReview: boolean }) {
  const t = useTranslations('backoffice.prospecting.import.scrapeMatches');
  const decide = useDecideScrapeMatch();
  const [error, setError] = useState<string | null>(null);
  const choose = async (decision: ScrapeMatchDecision) => {
    setError(null);
    try {
      await decide.mutateAsync({ id: match.id, decision });
    } catch (caught) {
      setError(caught instanceof StaffApiError && caught.message ? caught.message : t('error'));
    }
  };
  return (
    <li className="flex flex-col gap-3 py-4">
      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-1">
          <p className="type-eyebrow text-fg-muted">{t('found')}</p>
          <p className="font-semibold">{match.name}</p>
          <p className="type-body-s text-fg-muted">
            {[match.category, match.neighborhood].filter(Boolean).join(' · ') || '—'}
          </p>
          <p className="type-body-s font-mono">
            {[match.phone_masked, match.website].filter(Boolean).join(' · ') || '—'}
          </p>
        </div>
        <div className="flex flex-col gap-1">
          <p className="type-eyebrow text-fg-muted">{t('candidate')}</p>
          {match.candidate_prospect_id ? (
            <Link
              href={prospectPath(match.candidate_prospect_id)}
              className="font-semibold text-action underline-offset-4 hover:underline"
            >
              {match.candidate_name}
            </Link>
          ) : (
            <p>—</p>
          )}
          <p className="type-body-s text-fg-muted">
            {match.candidate_neighborhoods.join(', ') || '—'}
          </p>
          <p className="type-body-s text-fg-muted">
            {t(`reasons.${match.reason}`, { share: formatShare(match.confidence) })}
          </p>
        </div>
      </div>
      {canReview ? (
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={decide.isPending || !match.candidate_prospect_id}
            onClick={() => void choose('same')}
          >
            {t('same')}
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={decide.isPending}
            onClick={() => void choose('different')}
          >
            {t('different')}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={decide.isPending}
            onClick={() => void choose('ignore')}
          >
            {t('ignore')}
          </Button>
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="type-body-s text-danger">
          {error}
        </p>
      ) : null}
    </li>
  );
}
