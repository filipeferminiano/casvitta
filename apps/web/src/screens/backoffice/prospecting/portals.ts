/**
 * Portal listing counts, looked up by a person (no scraping: the portals block automated access
 * and legal has not approved a source). Staff open a web search limited to each portal, count the
 * broker's listings and type the number; it is stored as a manual `active_listings` record with
 * the portal as source, and scoring takes the highest count across sources.
 */

export type Portal = { key: string; name: string; domain: string };

export const PORTALS: readonly Portal[] = [
  { key: 'zap', name: 'ZAP Imóveis', domain: 'zapimoveis.com.br' },
  { key: 'vivareal', name: 'Viva Real', domain: 'vivareal.com.br' },
  { key: 'olx', name: 'OLX', domain: 'olx.com.br' },
  { key: 'imovelweb', name: 'Imovelweb', domain: 'imovelweb.com.br' },
];

/** Source label stored with the count, e.g. "ZAP Imóveis (manual)". */
export function portalSourceLabel(portal: Portal): string {
  return `${portal.name} (manual)`;
}

/** A Google search for the broker's name (and CRECI digits, when known) on one portal. */
export function portalSearchUrl(portal: Portal, name: string, creci: string | null): string {
  const terms = [`site:${portal.domain}`, `"${name.replace(/"/g, '').trim()}"`];
  const digits = creci?.replace(/\D/g, '');
  if (digits) terms.push(`OR "${digits}"`);
  return `https://www.google.com/search?q=${encodeURIComponent(terms.join(' '))}`;
}

/** Parses "75", "1.234" or " 0 " into a count; null when it is not a whole number. */
export function parseCount(raw: string): number | null {
  const text = raw.trim().replace(/\./g, '');
  if (!/^\d{1,6}$/.test(text)) return null;
  return Number(text);
}

type CountRecord = {
  field: string;
  source_label: string | null;
  value: unknown;
  collected_at: string;
  review_status: string;
};

/** The newest count typed for each portal, by portal key. */
export function latestCounts(
  records: readonly CountRecord[],
): Record<string, { count: number; collectedAt: string }> {
  const out: Record<string, { count: number; collectedAt: string }> = {};
  for (const portal of PORTALS) {
    const label = portalSourceLabel(portal);
    const latest = records
      .filter(
        (r) =>
          r.field === 'active_listings' &&
          r.source_label === label &&
          r.review_status !== 'rejected' &&
          typeof r.value === 'number',
      )
      .sort((a, b) => b.collected_at.localeCompare(a.collected_at))[0];
    if (latest)
      out[portal.key] = { count: latest.value as number, collectedAt: latest.collected_at };
  }
  return out;
}
