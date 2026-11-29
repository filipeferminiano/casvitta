'use client';

import { Badge, Button, ErrorState, LoadingState } from '@casvitta/ui';
import { useTranslations } from 'next-intl';
import type { ReactNode } from 'react';

/** Title, actions and the loading / error states shared by the host screens. */
export function HostFrame({
  eyebrow,
  title,
  lead,
  actions,
  demo,
  loading,
  error,
  onRetry,
  children,
}: {
  eyebrow?: ReactNode;
  title: string;
  lead?: ReactNode;
  actions?: ReactNode;
  demo?: boolean;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  children?: ReactNode;
}) {
  const t = useTranslations('travel.host');
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          {eyebrow ? <p className="type-caption">{eyebrow}</p> : null}
          <h1 className="flex items-center gap-3 type-display-l">
            {title}
            {demo ? <Badge variant="demo">{t('demo')}</Badge> : null}
          </h1>
          {lead ? <p className="type-body-s text-fg-muted">{lead}</p> : null}
        </div>
        {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
      </header>
      {loading ? (
        <LoadingState title={t('loading')} />
      ) : error ? (
        <ErrorState
          title={t('error.title')}
          stillWorks={t('error.text')}
          primaryAction={
            onRetry ? <Button onClick={onRetry}>{t('error.retry')}</Button> : undefined
          }
        />
      ) : (
        children
      )}
    </div>
  );
}

/** "16–20/07" from two yyyy-mm-dd days. */
export function shortRange(start: string, end: string): string {
  const s = `${start.slice(8, 10)}/${start.slice(5, 7)}`;
  const e = `${end.slice(8, 10)}/${end.slice(5, 7)}`;
  return start.slice(5, 7) === end.slice(5, 7) ? `${start.slice(8, 10)}–${e}` : `${s}–${e}`;
}

export const REQUEST_TONE = {
  new: 'info',
  contract_sent: 'attention',
  deposit_registered: 'success',
  declined: 'neutral',
  conflict: 'danger',
  expired: 'neutral',
} as const;
