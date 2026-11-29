/**
 * Casvitta Viagens, the host's side (app host, signed in). Live API only: these screens never
 * fall back to demo fixtures. Mutations refresh the host queries so the calendar, the requests and
 * the dashboard always agree.
 */
import type { components } from '@casvitta/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from '@/lib/api';

type S = components['schemas'];
export type HostPrivate = S['HostPrivateOut'];
export type HostIn = S['HostIn'];
export type HostKindValue = S['HostKind'];
export type HostDocumentKind = S['HostDocumentKind'];
export type HostStay = S['HostStayOut'];
export type HostStaySummary = S['HostStaySummary'];
export type HostStayIn = S['StayIn'];
export type RatePeriodIn = S['RatePeriodIn'];
export type HostBlock = S['HostBlockOut'];
export type IcalFeed = S['IcalFeedOut'];
export type HostRequest = S['HostRequestOut'];
export type HostDashboard = S['HostDashboard'];
export type RespondOut = S['RespondOut'];
export type PublishBlocker = S['PublishOut']['publish_blockers'][number];

/** API error with the server's pt-BR message (shown as is). */
export class TravelHostError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

type Result<T> = { data?: T; error?: unknown; response: Response };

function check<T>(result: Result<T>): T {
  if (result.error !== undefined || !result.response.ok) {
    const body = result.error as { error?: { code?: string; message?: string } } | undefined;
    throw new TravelHostError(
      body?.error?.code ?? 'unknown',
      body?.error?.message ?? '',
      result.response.status,
    );
  }
  return result.data as T;
}

const KEY = ['travel-host'] as const;

/** The host profile; null when this account has none yet (404). */
export function useHost(enabled = true) {
  return useQuery({
    queryKey: [...KEY, 'host'],
    enabled,
    queryFn: async () => {
      const result = await api.GET('/v1/travel/host');
      if (result.response.status === 404) return null;
      return check(result);
    },
    retry: false,
  });
}

export function useHostStays(enabled = true) {
  return useQuery({
    queryKey: [...KEY, 'stays'],
    queryFn: async () => check(await api.GET('/v1/travel/stays')),
    enabled,
  });
}

export function useHostStay(code: string) {
  return useQuery({
    queryKey: [...KEY, 'stay', code],
    queryFn: async () =>
      check(await api.GET('/v1/travel/stays/{code}', { params: { path: { code } } })),
  });
}

export function useHostRequests() {
  return useQuery({
    queryKey: [...KEY, 'requests'],
    queryFn: async () => check(await api.GET('/v1/travel/requests')),
  });
}

export function useHostDashboard() {
  return useQuery({
    queryKey: [...KEY, 'dashboard'],
    queryFn: async () => check(await api.GET('/v1/travel/dashboard')),
  });
}

function useHostMutation<I, O>(fn: (input: I) => Promise<O>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: KEY });
    },
  });
}

export const useSaveHost = () =>
  useHostMutation(async (body: HostIn) => check(await api.PUT('/v1/travel/host', { body })));

export const useUploadDocument = () =>
  useHostMutation(async ({ kind, file }: { kind: HostDocumentKind; file: File }) => {
    const form = new FormData();
    form.set('kind', kind);
    form.set('file', file);
    return check(
      await api.POST('/v1/travel/host/documents', {
        // openapi-fetch sends FormData as is when the body is FormData.
        body: form as unknown as { kind: HostDocumentKind; file: string },
        bodySerializer: (b) => b as unknown as FormData,
      }),
    );
  });

export const useSubmitVerification = () =>
  useHostMutation(async () => check(await api.POST('/v1/travel/host/verification')));

export const useCreateStay = () =>
  useHostMutation(async (body: HostStayIn) => check(await api.POST('/v1/travel/stays', { body })));

export const useUpdateStay = (code: string) =>
  useHostMutation(async (body: Partial<HostStayIn>) =>
    check(
      await api.PATCH('/v1/travel/stays/{code}', {
        params: { path: { code } },
        body: body as Record<string, never>,
      }),
    ),
  );

export const useSetRates = (code: string) =>
  useHostMutation(async (periods: RatePeriodIn[]) =>
    check(
      await api.PUT('/v1/travel/stays/{code}/rates', {
        params: { path: { code } },
        body: { periods },
      }),
    ),
  );

export const useAddBlock = (code: string) =>
  useHostMutation(async (body: { starts_on: string; ends_on: string }) =>
    check(await api.POST('/v1/travel/stays/{code}/blocks', { params: { path: { code } }, body })),
  );

export const useDeleteBlock = (code: string) =>
  useHostMutation(async (blockId: string) =>
    check(
      await api.DELETE('/v1/travel/stays/{code}/blocks/{block_id}', {
        params: { path: { code, block_id: blockId } },
      }),
    ),
  );

export const useAddFeed = (code: string) =>
  useHostMutation(async (body: { platform: S['IcalPlatform']; url: string }) =>
    check(await api.POST('/v1/travel/stays/{code}/feeds', { params: { path: { code } }, body })),
  );

export const useDeleteFeed = (code: string) =>
  useHostMutation(async (feedId: string) =>
    check(
      await api.DELETE('/v1/travel/stays/{code}/feeds/{feed_id}', {
        params: { path: { code, feed_id: feedId } },
      }),
    ),
  );

export const useSyncStay = (code: string) =>
  useHostMutation(async () =>
    check(await api.POST('/v1/travel/stays/{code}/sync', { params: { path: { code } } })),
  );

export const usePublishStay = (code: string) =>
  useHostMutation(async () =>
    check(await api.POST('/v1/travel/stays/{code}/publish', { params: { path: { code } } })),
  );

export const useUnpublishStay = (code: string) =>
  useHostMutation(async () =>
    check(await api.POST('/v1/travel/stays/{code}/unpublish', { params: { path: { code } } })),
  );

type RequestAction =
  | { action: 'accept'; code: string }
  | { action: 'deposit'; code: string }
  | { action: 'decline'; code: string; reason: string }
  | { action: 'propose'; code: string; checkin: string; checkout: string };

export const useRespondRequest = () =>
  useHostMutation(async (input: RequestAction): Promise<RespondOut> => {
    const path = { params: { path: { code: input.code } } };
    switch (input.action) {
      case 'accept':
        return check(await api.POST('/v1/travel/requests/{code}/accept', path));
      case 'deposit':
        return check(await api.POST('/v1/travel/requests/{code}/deposit', path));
      case 'decline':
        return check(
          await api.POST('/v1/travel/requests/{code}/decline', {
            ...path,
            body: { reason: input.reason },
          }),
        );
      case 'propose':
        return check(
          await api.POST('/v1/travel/requests/{code}/propose', {
            ...path,
            body: { checkin: input.checkin, checkout: input.checkout },
          }),
        );
    }
  });

export type HostDestination = S['HostDestinationOut'];

export function useHostDestinations() {
  return useQuery({
    queryKey: [...KEY, 'destinations'],
    queryFn: async () => check(await api.GET('/v1/travel/destinations')),
    staleTime: 60 * 60 * 1000,
  });
}

/**
 * For the side nav: does this account have a host profile? A plain request that treats 401/404
 * as "no" and never triggers the sign-in redirect of the API client (the demo app has no session).
 */
export function useHostProbe(enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, 'probe'],
    queryFn: async (): Promise<boolean> => {
      const response = await fetch('/api/v1/travel/host', { credentials: 'include' });
      return response.ok;
    },
    enabled,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}
