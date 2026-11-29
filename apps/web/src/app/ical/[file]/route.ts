import { API_INTERNAL_URL } from '@/lib/api';

/**
 * /ical/{token}.ics: a stay's busy dates for Airbnb, Booking… (TB3). Proxies the API so the link
 * hosts paste lives on casvitta.com.br. Only dates go out; the token is opaque.
 */
export async function GET(_request: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  if (!/^[A-Za-z0-9_-]{8,64}\.ics$/.test(file)) return new Response('Not found', { status: 404 });
  const response = await fetch(`${API_INTERNAL_URL}/v1/public/travel/ical/${file}`, {
    cache: 'no-store',
  });
  if (!response.ok) return new Response('Not found', { status: 404 });
  return new Response(await response.text(), {
    headers: {
      'Content-Type': 'text/calendar; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
