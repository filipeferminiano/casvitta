import { toBankQuery, type BankFilters } from '@/lib/bank-search-params';
import { getBankListings } from '@/lib/data/bank-listings';

import { BankResultsView } from './BankListScreen';

/**
 * Server part of /leilao: reads one page and renders it. An unknown neighborhood slug (404 from
 * the API) falls back to the whole city with a note instead of an error page.
 */
export async function BankResults({
  filters,
  cityName,
}: {
  filters: BankFilters;
  cityName: string;
}) {
  let page = await getBankListings(toBankQuery(filters));
  let unknownNeighborhood = false;
  if (!page && filters.neighborhood) {
    unknownNeighborhood = true;
    page = await getBankListings(toBankQuery({ ...filters, neighborhood: null }));
  }
  const shown = unknownNeighborhood ? { ...filters, neighborhood: null } : filters;
  return (
    <BankResultsView
      filters={shown}
      cityName={cityName}
      unknownNeighborhood={unknownNeighborhood}
      page={
        page ?? {
          items: [],
          total: 0,
          modality_counts: [],
          list_generated_on: null,
          estimates_available: false,
          market_source: null,
        }
      }
    />
  );
}
