/**
 * Count of the bank's listings for a place in the marketplace search (P4, mockup 69 option B).
 * Null when the feature is off, the place has none, or the API fails: the tab is not shown.
 */
import { bankCityPath } from '@/lib/bank-search-params';
import { getBankListings } from '@/lib/data/bank-listings';

export type BankTab = { count: number; href: string };

export async function getBankTab(
  state: string,
  city: string,
  neighborhood?: string | null,
): Promise<BankTab | null> {
  const page = await getBankListings({ state, city, neighborhood, limit: 1 }).catch(() => null);
  if (!page || page.total === 0) return null;
  return { count: page.total, href: bankCityPath(state, city, neighborhood) };
}
