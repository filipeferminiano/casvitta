import type { Metadata } from 'next';
import { notFound, permanentRedirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { getBuilding, isRedirect } from '@/lib/data/market';
import { marketMetadata } from '@/lib/market-metadata';
import { BuildingScreen } from '@/screens/market/BuildingScreen';
import { buildingSummary } from '@/screens/market/summaries';

export const revalidate = 86400;

type Props = { params: Promise<{ cidade: string; bairro: string; predio: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { cidade, bairro, predio } = await params;
  const page = await getBuilding(cidade, bairro, predio);
  if (!page || isRedirect(page)) return {};
  const t = await getTranslations('market.building');
  const name = page.building.name;
  const neighborhood = page.neighborhood.name;
  const number = page.street_number.toLocaleString('pt-BR');
  // Keyword map #3, with the full address people search for: "[Nome], [Rua], [número] –
  // [Bairro], São Paulo"; an address-named building leads with the address.
  return marketMetadata({
    title: t('metaTitle', {
      named: page.named ? 'true' : 'false',
      name,
      street: page.street.name,
      number,
      neighborhood,
    }),
    description: buildingSummary(page, t),
    path: page.building.path,
    indexable: page.gate.indexable,
  });
}

export default async function Page({ params }: Props) {
  const { cidade, bairro, predio } = await params;
  const page = await getBuilding(cidade, bairro, predio);
  if (!page) notFound();
  if (isRedirect(page)) permanentRedirect(page.path);
  return <BuildingScreen page={page} />;
}
