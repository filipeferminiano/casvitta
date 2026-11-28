/**
 * GA4 `content_group` for a page, from its site and path: one mapping for every route
 * (docs/analytics.md). Only Casvitta Viagens is mapped so far; other pages send none.
 */
export type ContentGroup =
  | 'travel_home'
  | 'travel_destination'
  | 'travel_results'
  | 'travel_peak_dates'
  | 'stay'
  | 'trip'
  | 'travel_invest'
  | 'travel_hosts'
  | 'travel_guide'
  | 'how_we_earn'
  | 'app_travel';

/** Fixed children of /viajar; any other first segment is a UF. */
const TRAVEL_SECTIONS: Record<string, ContentGroup> = {
  seguranca: 'travel_guide',
  investir: 'travel_invest',
  anunciar: 'travel_hosts',
  hospedagem: 'stay',
  pedido: 'trip',
};

function travelGroup(parts: string[]): ContentGroup {
  // parts: path segments after "viajar"
  const [first, , third] = parts;
  if (!first) return 'travel_home';
  const section = TRAVEL_SECTIONS[first];
  if (section) return section;
  if (!third) return 'travel_destination'; // /viajar/[uf]/[cidade]
  return third === 'hospedagens' ? 'travel_results' : 'travel_peak_dates';
}

export function contentGroupOf(site: string, pathname: string): ContentGroup | undefined {
  const parts = pathname.split('/').filter(Boolean);
  if (site === 'app') {
    // The app host serves /viagens/… (and /app/viagens/… inside Next) plus the Temporada tab of a
    // property (/imoveis/[id]/temporada).
    const path = parts[0] === 'app' ? parts.slice(1) : parts;
    if (path[0] === 'viagens' || (path[0] === 'imoveis' && path[2] === 'temporada')) {
      return 'app_travel';
    }
    return undefined;
  }
  if (site !== 'marketplace') return undefined;
  if (parts[0] === 'viajar') return travelGroup(parts.slice(1));
  if (parts[0] === 'como-ganhamos-dinheiro') return 'how_we_earn';
  return undefined;
}
