'use client';

import {
  BackofficeShell,
  EnvironmentBadge,
  type BackofficeNavGroup,
  type BackofficeNavItem,
} from '@casvitta/ui/backoffice';
import {
  BedDouble,
  ClipboardList,
  FileText,
  Globe,
  House,
  Landmark,
  LayoutGrid,
  MapPinned,
  Plug,
  Receipt,
  Search,
  Settings,
  Upload,
  Users,
} from 'lucide-react';
import { TooltipProvider } from '@casvitta/ui';
import Link from 'next/link';
import { useSelectedLayoutSegments } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useState, type ReactNode } from 'react';

import { can, signOutStaff, useOverview, useStaffMe } from '@/lib/data/staff';
import { useStaffTravelHosts } from '@/lib/data/staff-travel';

import { GlobalSearch } from './GlobalSearch';

import { ReauthProvider } from './ReauthProvider';

/** Visible paths on admin.casvitta.com.br (the proxy serves them from /bo/*). */
export const BO_PATHS = {
  overview: '/',
  creci: '/creci',
  captures: '/captacoes',
  moderation: '/moderacao',
  bankListings: '/bancos',
  pages: '/paginas',
  accounts: '/contas',
  revenue: '/receita',
  team: '/equipe',
  prospectingQueue: '/prospeccao',
  prospectingImport: '/prospeccao/importacao',
  travelHosts: '/anfitrioes',
  supplyTargets: '/oferta/ruas',
  supplySources: '/oferta/fontes',
} as const;

export type BoModule = keyof typeof BO_PATHS;

const ICONS: Record<BoModule, BackofficeNavItem['icon']> = {
  overview: House,
  creci: FileText,
  captures: Users,
  moderation: ClipboardList,
  bankListings: Landmark,
  pages: Globe,
  accounts: LayoutGrid,
  revenue: Receipt,
  team: Settings,
  prospectingQueue: Search,
  prospectingImport: Upload,
  travelHosts: BedDouble,
  supplyTargets: MapPinned,
  supplySources: Plug,
};

const SEGMENT: Record<string, BoModule> = {
  creci: 'creci',
  captacoes: 'captures',
  moderacao: 'moderation',
  bancos: 'bankListings',
  paginas: 'pages',
  contas: 'accounts',
  receita: 'revenue',
  equipe: 'team',
  anfitrioes: 'travelHosts',
};

export type QueueCounts = Partial<Record<BoModule, number>>;

export function StaffShell({ children }: { children: ReactNode }) {
  const t = useTranslations('backoffice.shell');
  const tRoles = useTranslations('backoffice.roles');
  const [segment, subsegment] = useSelectedLayoutSegments();
  const active: BoModule =
    segment === 'prospeccao'
      ? subsegment === 'importacao'
        ? 'prospectingImport'
        : 'prospectingQueue'
      : segment === 'oferta'
        ? subsegment === 'fontes'
          ? 'supplySources'
          : 'supplyTargets'
        : segment
          ? (SEGMENT[segment] ?? 'overview')
          : 'overview';
  const me = useStaffMe().data;
  const overview = useOverview().data;
  const travel = Boolean(me?.modules.includes('travel') && can(me, 'travel.hosts.view'));
  const hostQueue = useStaffTravelHosts('in_review', travel).data;
  const counts: QueueCounts = {
    creci: overview?.tiles.creci_pending,
    travelHosts: hostQueue?.counts.in_review,
    captures: overview?.queue.find((q) => q.key === 'owner_requests')?.count,
  };
  const [leaving, setLeaving] = useState(false);

  const item = (key: BoModule): BackofficeNavItem => ({
    key,
    href: BO_PATHS[key],
    label: t(`items.${key}`),
    icon: ICONS[key],
    current: active === key,
    count: counts?.[key],
    countTone: 'attention',
    countLabel: counts?.[key] ? t('countLabel', { count: counts[key] }) : undefined,
  });

  const groups: BackofficeNavGroup[] = [
    { key: 'home', items: [item('overview')] },
    {
      key: 'operation',
      label: t('groups.operation'),
      items: [item('creci'), item('captures'), item('moderation'), item('bankListings')],
    },
    // Oferta shows only the screens already built (Fila, Fontes e Analytics come with SUP-3+).
    ...(me?.modules.includes('supply') && can(me, 'supply.view')
      ? [
          {
            key: 'supply',
            label: t('groups.supply'),
            items: [item('supplyTargets'), item('supplySources')],
          },
        ]
      : []),
    ...(me?.modules.includes('prospecting') && can(me, 'prospecting.view')
      ? [
          {
            key: 'prospecting',
            label: t('groups.prospecting'),
            items: [item('prospectingQueue'), item('prospectingImport')],
          },
        ]
      : []),
    // Casvitta Viagens: the host verification queue (affiliate screens arrive with TR-D2).
    ...(travel ? [{ key: 'travel', label: t('groups.travel'), items: [item('travelHosts')] }] : []),
    { key: 'social', label: t('groups.social'), items: [item('pages')] },
    { key: 'clients', label: t('groups.clients'), items: [item('accounts'), item('revenue')] },
    { key: 'system', label: t('groups.system'), items: [item('team')] },
  ];

  return (
    <TooltipProvider>
      <ReauthProvider>
        <BackofficeShell
          brand={t('brand')}
          badge={t('badge')}
          homeHref={BO_PATHS.overview}
          homeLabel={t('home')}
          navLabel={t('nav')}
          skipLabel={t('skip')}
          linkAs={Link}
          groups={groups}
          search={<GlobalSearch />}
          badges={
            me ? (
              <EnvironmentBadge
                environment={me.environment}
                label={t(`environment.${me.environment}`)}
              />
            ) : null
          }
          footer={
            me ? (
              <div className="flex flex-col gap-0.5">
                <span className="text-white">
                  {t('who', { name: me.name.split(' ')[0] ?? me.name, role: tRoles(me.role) })}
                </span>
                <span>{t('footerNote')}</span>
                <button
                  type="button"
                  className="mt-2 inline-flex min-h-11 items-center gap-2 self-start rounded-control text-white underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-white"
                  disabled={leaving}
                  onClick={async () => {
                    setLeaving(true);
                    await signOutStaff();
                    // Full reload on purpose: drops every cached query of the session.
                    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
                    window.location.assign('/entrar');
                  }}
                >
                  {leaving ? t('signingOut') : t('signOut')}
                </button>
              </div>
            ) : null
          }
        >
          {children}
        </BackofficeShell>
      </ReauthProvider>
    </TooltipProvider>
  );
}
