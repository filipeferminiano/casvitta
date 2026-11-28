import { cn } from '@casvitta/ui';
import {
  Building,
  Building2,
  House,
  LandPlot,
  Store,
  Tractor,
  type LucideIcon,
} from 'lucide-react';
import { useTranslations } from 'next-intl';

import type { BankPropertyType, SaleModality } from '@/lib/data/bank-listings';

/**
 * Small pieces shared by the bank listing pages (mockups 62–69). No CRECI and no broker on any
 * of them: the bank sells directly (CLAUDE.md rule 13).
 */

const TYPE_ICONS: Record<BankPropertyType, LucideIcon> = {
  apartment: Building2,
  house: House,
  land: LandPlot,
  commercial: Store,
  rural: Tractor,
  other: Building,
};

/** Modality, always as text (outlined chip). */
export function ModalityChip({ modality }: { modality: SaleModality }) {
  const t = useTranslations('bankListings.modality');
  return (
    <span className="inline-flex items-center rounded-chip border border-fg px-1.5 py-0.5 text-[12px] leading-4 font-semibold text-fg">
      {t(modality)}
    </span>
  );
}

export function SaleByCaixaChip() {
  const t = useTranslations('bankListings');
  return (
    <span className="inline-flex items-center rounded-chip bg-subtle px-1.5 py-0.5 text-[12px] leading-4 font-semibold text-fg-strong">
      {t('saleByCaixa')}
    </span>
  );
}

/**
 * Stands in for photos and maps: we host no photos (terms not cleared) and have no coordinates.
 * Property type icon on the blueprint grid, plus "Fotos na página da CAIXA".
 */
export function NoPhotoBlock({
  type,
  size = 'card',
  className,
}: {
  type: BankPropertyType;
  size?: 'card' | 'page';
  className?: string;
}) {
  const t = useTranslations('bankListings');
  const Icon = TYPE_ICONS[type];
  const page = size === 'page';
  return (
    <div
      className={cn(
        'relative flex items-center justify-center overflow-hidden border-line bg-canvas',
        'bg-[linear-gradient(var(--color-ink-100)_1px,transparent_1px),linear-gradient(90deg,var(--color-ink-100)_1px,transparent_1px)] bg-[size:24px_24px]',
        page ? 'h-48 rounded-card border md:h-64' : 'h-28 border-b',
        className,
      )}
    >
      <Icon
        aria-hidden="true"
        strokeWidth={1.2}
        className={cn('text-ink-300', page ? 'size-16' : 'size-10')}
      />
      <span className="absolute bottom-2 left-2 inline-flex items-center gap-1.5 rounded-control border border-line bg-panel px-2 py-1 type-caption text-fg-strong">
        <Icon aria-hidden="true" strokeWidth={1.6} className="size-3.5" />
        {t('photos')}
      </span>
    </div>
  );
}

const RISKS = ['0', '1', '2', '3'] as const;

/** "Antes de dar um lance": occupancy, debts, short deadlines, financing (mockups 62, 65). */
export function RiskList({ className }: { className?: string }) {
  const t = useTranslations('bankListings.risk');
  return (
    <section
      aria-labelledby="antes-do-lance"
      className={cn('flex flex-col gap-3 rounded-card border border-line bg-panel p-5', className)}
    >
      <h2 id="antes-do-lance" className="type-body font-semibold">
        {t('title')}
      </h2>
      <ul className="flex flex-col gap-2">
        {RISKS.map((i) => (
          <li key={i} className="flex gap-3 type-body-s text-fg-strong">
            <span aria-hidden="true" className="text-fg-muted">
              –
            </span>
            {t(`items.${i}`)}
          </li>
        ))}
      </ul>
      <p className="type-body-s font-semibold">{t('lawyer')}</p>
    </section>
  );
}

/** "A venda é feita pela CAIXA. A Casvitta não realiza leilões nem recebe pagamentos." */
export function NotSellerNote({ className }: { className?: string }) {
  const t = useTranslations('bankListings');
  return <p className={cn('type-caption', className)}>{t('notSeller')}</p>;
}

/** "Sim" / "Não" / "Não informado" as text. */
export function useYesNo() {
  const t = useTranslations('bankListings.yesNo');
  return (value: boolean | null | undefined) =>
    value === true ? t('yes') : value === false ? t('no') : t('unknown');
}
