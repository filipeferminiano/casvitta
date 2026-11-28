/**
 * Casvitta Viagens (docs/plans/TRAVEL_PLAN.md). Server-side reads, three modes like the bank
 * listings:
 *
 * - live ('travel' in NEXT_PUBLIC_LIVE, or NEXT_PUBLIC_USE_MOCKS=false): the public API, cached
 *   with TRAVEL_TAG. While the API keeps TRAVEL_PUBLIC off it answers 404 and travel is OFF;
 * - development without the live flag: the fictitious export in mocks/travel-demo.json
 *   (regenerate with `uv run python -m app.scripts.export_travel_demo`);
 * - any other build (production with the area not live): OFF. No "Viajar" in the menus and the
 *   /viajar routes answer 404.
 */
import type { components } from '@casvitta/api-client';

import { API_INTERNAL_URL } from '@/lib/api';
import { isLive } from '@/lib/live';
import demo from '@/mocks/travel-demo.json';

type Schemas = components['schemas'];
export type TravelHome = Schemas['TravelHome'];
export type DestinationCard = Schemas['DestinationCard'];
export type PeakDateOut = Schemas['PeakDateOut'];
export type DestinationKind = Schemas['DestinationKind'];
export type MacroRegion = Schemas['MacroRegion'];

export const TRAVEL_TAG = 'travel';
export const TRAVEL_REVALIDATE_SECONDS = 900;
/** Part of every cached request URL; bump when the payload shape changes. */
const PAYLOAD_VERSION = 'travel1';

export type TravelMode = 'live' | 'demo' | 'off';

export function travelMode(): TravelMode {
  if (isLive('travel')) return 'live';
  return process.env.NODE_ENV === 'production' ? 'off' : 'demo';
}

type Demo = { home: TravelHome };
const DEMO = demo as unknown as Demo;

/** `path` relative to /v1/public/travel. Null on 404 (public flag off, or not found). */
async function read<T>(path: string): Promise<T | null> {
  const separator = path.includes('?') ? '&' : '?';
  const response = await fetch(
    `${API_INTERNAL_URL}/v1/public/travel${path}${separator}v=${PAYLOAD_VERSION}`,
    { next: { tags: [TRAVEL_TAG], revalidate: TRAVEL_REVALIDATE_SECONDS } },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`travel API ${response.status} for ${path}`);
  return (await response.json()) as T;
}

/** The /viajar payload. Null means travel is OFF. */
export async function getTravelHome(): Promise<TravelHome | null> {
  const mode = travelMode();
  if (mode === 'off') return null;
  if (mode === 'demo') return DEMO.home;
  return read<TravelHome>('/home');
}

/**
 * Whether "Viajar" shows in the menus. Decided at build time by the live area alone, so the
 * marketplace layout makes no extra request (and keeps its cache time): production adds 'travel'
 * to NEXT_PUBLIC_LIVE at launch, together with TRAVEL_PUBLIC on the API.
 */
export function travelEnabled(): boolean {
  return travelMode() !== 'off';
}

/** Route of a destination: /viajar/{uf}/{cidade} with the UF in lower case. */
export const destinationPath = (d: { state: string; slug: string }) =>
  `/viajar/${d.state.toLowerCase()}/${d.slug}`;

export const resultsPath = (d: { state: string; slug: string }) =>
  `${destinationPath(d)}/hospedagens`;
