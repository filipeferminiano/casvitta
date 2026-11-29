import type { Metadata } from 'next';
import { notFound, permanentRedirect } from 'next/navigation';
import { getTranslations } from 'next-intl/server';

import { getBankTab } from '@/lib/data/bank-tab';
import { MIN_LISTINGS_INDEXABLE, getLiveListings } from '@/lib/data/listings';
import { getNeighborhood, isRedirect } from '@/lib/data/market';
import { marketMetadata } from '@/lib/market-metadata';
import { ListingsScreen, type Transaction } from '@/screens/market/ListingsScreen';

export const revalidate = 3600;

type Props = { params: Promise<{ transacao: string; cidade: string; bairro: string }> };

async function load(transacao: string, cidade: string, bairro: string) {
  if (transacao !== 'venda' && transacao !== 'aluguel') return null;
  const neighborhood = await getNeighborhood(cidade, bairro);
  if (!neighborhood) return null;
  if (isRedirect(neighborhood)) {
    return { redirect: `/imoveis/${transacao}/${cidade}/${lastSegment(neighborhood.path)}` };
  }
  const listings = await getLiveListings({
    transaction: transacao === 'venda' ? 'sale' : 'rent',
    city: cidade,
    neighborhood: bairro,
  });
  return { redirect: null, transaction: transacao as Transaction, neighborhood, listings };
}

const lastSegment = (path: string) => path.split('/').filter(Boolean).at(-1) ?? '';

/**
 * Keyword map #7. Indexable (index, follow; self canonical) with at least one live listing of the
 * transaction. An empty page stays noindex, follow: it would read as a soft 404.
 */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { transacao, cidade, bairro } = await params;
  const data = await load(transacao, cidade, bairro);
  if (!data || data.redirect !== null) return {};
  const t = await getTranslations('market.listings');
  const where = data.neighborhood.neighborhood.in_name ?? data.neighborhood.neighborhood.name;
  const rent = data.transaction === 'aluguel';
  return marketMetadata({
    title: t(rent ? 'metaTitleRent' : 'metaTitleSale', { where, count: data.listings.length }),
    description: t(rent ? 'zeroRent' : 'zeroSale', { where }),
    path: `/imoveis/${transacao}/${cidade}/${bairro}`,
    indexable: data.listings.length >= MIN_LISTINGS_INDEXABLE,
  });
}

export default async function Page({ params }: Props) {
  const { transacao, cidade, bairro } = await params;
  const data = await load(transacao, cidade, bairro);
  if (!data) notFound();
  if (data.redirect !== null) permanentRedirect(data.redirect);
  const bankTab = transacao === 'venda' ? await getBankTab('SP', cidade, bairro) : null;
  return <ListingsScreen {...data} street={null} bankTab={bankTab} />;
}
