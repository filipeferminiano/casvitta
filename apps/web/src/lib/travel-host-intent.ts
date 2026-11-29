/**
 * "This sign-up is a host's" (Casvitta Viagens). The e-mailed link opens in a new tab, so the
 * intent lives in localStorage for a day; the confirm page then opens the host onboarding on the
 * app host instead of the broker signup.
 */
import { api } from '@/lib/api';

const KEY = 'casvitta.travel.host-signup';
const TTL_MS = 24 * 60 * 60 * 1000;
export const HOST_ONBOARDING_PATH = '/viagens/cadastro';

export function rememberHostIntent(): void {
  window.localStorage.setItem(KEY, String(Date.now() + TTL_MS));
}

/** Reads and clears the intent (one use). */
export function takeHostIntent(): boolean {
  if (typeof window === 'undefined') return false;
  const until = Number(window.localStorage.getItem(KEY));
  window.localStorage.removeItem(KEY);
  return Number.isFinite(until) && until > Date.now();
}

/** The host onboarding on the app host, carrying this session (one-time handoff code). */
export async function hostOnboardingUrl(appOrigin: string): Promise<string> {
  const { data } = await api.POST('/v1/auth/handoff');
  if (!data) throw new Error('handoff failed');
  const params = new URLSearchParams({ code: data.code, next: HOST_ONBOARDING_PATH });
  return `${appOrigin}/api/session/continue?${params}`;
}
