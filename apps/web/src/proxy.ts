import { NextResponse, type NextRequest } from 'next/server';

import { customDomainSlug } from '@/lib/custom-domains';
import {
  canonicalHost,
  isCustomDomainCandidate,
  resolveSite,
  routeRequest,
  withoutTrailingSlash,
  type Site,
} from '@/lib/hosts';
import { isLive } from '@/lib/live';

const ROOT_DOMAIN = process.env.ROOT_DOMAIN ?? 'localhost:3000';
const APP_SUBDOMAIN = process.env.APP_SUBDOMAIN ?? 'app';

/** Routes each host to its route group (see src/lib/hosts.ts). */
export async function proxy(request: NextRequest) {
  const host = request.headers.get('x-forwarded-host') ?? request.headers.get('host') ?? '';
  const apex = canonicalHost(host, ROOT_DOMAIN);
  // Next's own trailing-slash redirect is off (next.config.ts, for PostHog's /ingest): do it here.
  const trimmed = withoutTrailingSlash(request.nextUrl.pathname);
  if (apex) {
    // One hop, permanent: https://www.casvitta.com.br/x/?y -> https://casvitta.com.br/x?y
    const path = trimmed ?? request.nextUrl.pathname;
    return NextResponse.redirect(`https://${apex}${path}${request.nextUrl.search}`, 301);
  }
  if (trimmed) {
    // On the host the visitor asked for (app., {slug}., custom domains).
    const url = new URL(trimmed + request.nextUrl.search, `${request.nextUrl.protocol}//${host}`);
    return NextResponse.redirect(url, 308);
  }
  let site: Site = resolveSite(host, ROOT_DOMAIN, APP_SUBDOMAIN);
  // A broker's own domain serves their page (active domains only; see lib/custom-domains).
  if (
    site.kind === 'marketplace' &&
    isLive('social') &&
    isCustomDomainCandidate(host, ROOT_DOMAIN)
  ) {
    const slug = await customDomainSlug(host);
    if (slug) site = { kind: 'landing', brokerSlug: slug };
  }
  const decision = routeRequest(site, request.nextUrl.pathname, ROOT_DOMAIN, APP_SUBDOMAIN);

  // Broker OS needs a session: signed-out visitors go to sign in on the marketplace host.
  // (cv_session only marks that a session exists; the API checks the real tokens.)
  if (site.kind === 'app' && isLive('accounts') && !request.cookies.has('cv_session')) {
    // Same-host hop: the route answers with an absolute redirect to the marketplace host.
    return NextResponse.redirect(new URL('/api/session/sign-in', request.url));
  }

  // Backoffice: staff only. Signed-out visitors land on its own sign-in page (same host).
  if (
    site.kind === 'backoffice' &&
    !request.cookies.has('cv_st_session') &&
    !request.nextUrl.pathname.startsWith('/entrar')
  ) {
    const url = request.nextUrl.clone();
    url.pathname = '/entrar';
    url.search = '';
    return NextResponse.redirect(url);
  }

  switch (decision.action) {
    case 'next':
      return NextResponse.next();
    case 'rewrite': {
      const url = request.nextUrl.clone();
      url.pathname = decision.pathname;
      return NextResponse.rewrite(url);
    }
    case 'redirect': {
      const url = request.nextUrl.clone();
      url.host = decision.host;
      url.pathname = decision.pathname;
      return NextResponse.redirect(url, 308);
    }
    case 'not-found': {
      const url = request.nextUrl.clone();
      url.pathname = '/_not-found';
      return NextResponse.rewrite(url, { status: 404 });
    }
  }
}

export const config = {
  // Skip Next internals, the PostHog rewrite (/ingest) and files with an extension (assets, icons).
  matcher: ['/((?!_next/|api/|ingest/|.*\\..*).*)'],
};
