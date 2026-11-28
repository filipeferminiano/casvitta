import { cn } from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';

const pill =
  'inline-flex min-h-11 items-center gap-2 rounded-pill border px-4 type-body-s font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus';

/**
 * P4 · mockup 69, option B: brokers' listings and the bank's listings in separate tabs. The
 * CAIXA tab is a link to /leilao for the same place (no second results engine). Rendered only
 * when the bank listings are on and the place has some.
 */
export function SearchSourceTabs({
  brokersCount,
  caixaCount,
  caixaHref,
}: {
  brokersCount: number;
  caixaCount: number;
  caixaHref: string;
}) {
  const t = useTranslations('bankListings.searchTab');
  return (
    <nav aria-label={t('label')} className="flex flex-wrap gap-2">
      <span aria-current="page" className={cn(pill, 'border-fg bg-fg text-white')}>
        {t('brokers')}
        <span className="font-mono text-[12px] tabular">
          {brokersCount.toLocaleString('pt-BR')}
        </span>
      </span>
      <Link
        href={caixaHref}
        className={cn(pill, 'border-line bg-panel text-fg hover:bg-subtle')}
        data-track="open_bank_listings"
        data-track-location="search_tab"
      >
        {t('caixa')}
        <span className="font-mono text-[12px] tabular text-fg-muted">
          {caixaCount.toLocaleString('pt-BR')}
        </span>
      </Link>
    </nav>
  );
}
