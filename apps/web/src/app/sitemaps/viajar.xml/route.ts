import {
  getTravelSitemap,
  peakPath,
  resultsPath,
  destinationPath,
  stayPath,
} from '@/lib/data/travel';
import { requestSite } from '@/lib/request-site';
import { urlset, xmlResponse } from '@/lib/sitemap-xml';

/**
 * Casvitta Viagens: /viajar, the safety guide, and only the indexable destination, results,
 * peak-date and stay pages (TRAVEL_PLAN.md §5). Empty (404) while travel is off.
 */
export async function GET() {
  const { site, origin } = await requestSite();
  if (site.kind !== 'marketplace') return xmlResponse(urlset([]), 404);
  const sitemap = await getTravelSitemap().catch(() => null);
  if (!sitemap) return xmlResponse(urlset([]), 404);
  const paths = [
    '/viajar',
    '/viajar/seguranca',
    ...sitemap.destinations.flatMap((d) => [
      destinationPath(d),
      resultsPath(d),
      ...d.peaks.map((key) => peakPath(d, key)),
    ]),
    ...sitemap.stays.map(stayPath),
  ];
  return xmlResponse(urlset(paths.map((path) => ({ url: `${origin}${path}` }))));
}
