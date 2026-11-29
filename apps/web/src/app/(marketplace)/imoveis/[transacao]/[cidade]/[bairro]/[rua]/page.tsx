import type { Metadata } from 'next';
import { notFound, permanentRedirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { MIN_LISTINGS_INDEXABLE, getLiveListings } from '@/lib/data/listings';
import { getNeighborhood, getStreet, isRedirect } from '@/lib/data/market';
import { marketMetadata } from '@/lib/market-metadata';
import { ListingsScreen, type Transaction } from '@/screens/market/ListingsScreen';

export const revalidate = 3600;

type Props = {
  params: Promise<{ transacao: string; cidade: string; bairro: string; rua: string }>;
};

async function load(transacao: string, cidade: string, bairro: string, rua: string) {
  if (transacao !== 'venda' && transacao !== 'aluguel') return null;
  const [neighborhood, street] = await Promise.all([
    getNeighborhood(cidade, bairro),
    getStreet(cidade, bairro, rua),
  ]);
  if (!neighborhood || !street) return null;
  // A merged or renamed street (or neighborhood) keeps resolving: 301 to the listings at its
  // current slug, one hop.
  if (isRedirect(neighborhood) || isRedirect(street)) {
    const [hood, road] = isRedirect(street)
      ? street.path.split('/').filter(Boolean).slice(-2)
      : [isRedirect(neighborhood) ? lastSegment(neighborhood.path) : bairro, rua];
    return { redirect: `/imoveis/${transacao}/${cidade}/${hood}/${road}` };
  }
  const listings = await getLiveListings({
    transaction: transacao === 'venda' ? 'sale' : 'rent',
    city: cidade,
    neighborhood: bairro,
    street: rua,
  });
  return { redirect: null, transaction: transacao as Transaction, neighborhood, street, listings };
}

const lastSegment = (path: string) => path.split('/').filter(Boolean).at(-1) ?? '';

/** Indexable with at least one live listing on the street (see the neighborhood page). */

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { transacao, cidade, bairro, rua } = await params;
  const data = await load(transacao, cidade, bairro, rua);
  if (!data || data.redirect !== null) return {};
  const t = await getTranslations('market.listings');
  const where = t('whereStreet', { street: data.street.street.name });
  const rent = data.transaction === 'aluguel';
  return marketMetadata({
    title: t(rent ? 'metaTitleRent' : 'metaTitleSale', { where, count: data.listings.length }),
    description: t(rent ? 'zeroRent' : 'zeroSale', { where }),
    path: `/imoveis/${transacao}/${cidade}/${bairro}/${rua}`,
    indexable: data.listings.length >= MIN_LISTINGS_INDEXABLE,
  });
}

export default async function Page({ params }: Props) {
  const { transacao, cidade, bairro, rua } = await params;
  const data = await load(transacao, cidade, bairro, rua);
  if (!data) notFound();
  if (data.redirect !== null) permanentRedirect(data.redirect);
  return <ListingsScreen {...data} />;
}
