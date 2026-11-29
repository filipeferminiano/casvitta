'use client';

import type { components } from '@casvitta/api-client';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { staffApi, unwrap } from '@/lib/staff-api';

/** Indexed supply (BO32 onwards) for the backoffice. The API enforces every permission. */

export type SupplyTarget = components['schemas']['TargetOut'];
export type SupplyTargetPage = components['schemas']['TargetPage'];
export type TargetStatus = components['schemas']['TargetStatus'];
export type TargetTransaction = components['schemas']['TargetTransaction'];
export type TargetHistoryItem = components['schemas']['TargetHistoryItem'];
export type DemandStatus = components['schemas']['DemandStatus'];
export type RecomputeResult = components['schemas']['RecomputeOut'];
export type CsvImportResult = components['schemas']['CsvImportOut'];

export type TargetFilters = { status?: TargetStatus; gap: boolean };

const ROOT = 'supply';
export const supplyKeys = {
  targets: (f: TargetFilters) => [ROOT, 'targets', f] as const,
  history: (id: string) => [ROOT, 'history', id] as const,
  demand: [ROOT, 'demand'] as const,
};

/** One street × transaction per row; the API caps a page at 500. */
export const TARGETS_LIMIT = 500;

function invalidate(client: QueryClient) {
  return client.invalidateQueries({ queryKey: [ROOT] });
}

export function useSupplyTargets(filters: TargetFilters) {
  return useQuery({
    queryKey: supplyKeys.targets(filters),
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/supply/targets', {
          params: {
            query: { status: filters.status, gap: filters.gap, limit: TARGETS_LIMIT },
          },
        }),
      ),
  });
}

export function useSupplyDemand() {
  return useQuery({
    queryKey: supplyKeys.demand,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/supply/demand')),
  });
}

export function useTargetHistory(id: string | null) {
  return useQuery({
    queryKey: supplyKeys.history(id ?? ''),
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/supply/targets/{target_id}/history', {
          params: { path: { target_id: id ?? '' } },
        }),
      ),
  });
}

export function useAddTarget() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      pageUrl: string;
      transaction: TargetTransaction;
      reason: string;
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/supply/targets', {
          body: { page_url: input.pageUrl, transaction: input.transaction, reason: input.reason },
        }),
      ),
    onSuccess: () => invalidate(client),
  });
}

export function useSetTargetStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: { id: string; status: TargetStatus; reason: string }) =>
      unwrap(
        await staffApi.PATCH('/v1/staff/supply/targets/{target_id}', {
          params: { path: { target_id: input.id } },
          body: { status: input.status, reason: input.reason },
        }),
      ),
    onSuccess: () => invalidate(client),
  });
}

const asForm = (body: unknown) => body as FormData;

export function useImportDemandCsv() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: { file: File; periodEnd: string; periodDays: number }) => {
      const form = new FormData();
      form.append('file', input.file);
      form.append('period_end', input.periodEnd);
      form.append('period_days', String(input.periodDays));
      return unwrap(
        await staffApi.POST('/v1/staff/supply/demand/csv', {
          body: asForm(form) as never,
          bodySerializer: asForm,
        }),
      );
    },
    onSuccess: () => invalidate(client),
  });
}

export function useRecomputeTargets() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await staffApi.POST('/v1/staff/supply/targets/recompute')),
    onSuccess: () => invalidate(client),
  });
}

// ------------------------------------------------------------------ BO35 · Fontes e execuções

export type SupplySource = components['schemas']['SourceOut'];
export type SupplySourcePage = components['schemas']['SourcePage'];
export type SupplySourceDetail = components['schemas']['SourceDetail'];
export type SupplyRun = components['schemas']['RunOut'];
export type SupplyBudget = components['schemas']['BudgetOut'];
export type PlatformRank = components['schemas']['PlatformRankOut'];
export type SourceFilters = { q: string; platform?: string; status?: string; offset: number };
export const SOURCES_PAGE = 100;

export function useSupplySources(filters: SourceFilters) {
  return useQuery({
    queryKey: [ROOT, 'sources', filters] as const,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/supply/sources', {
          params: {
            query: {
              q: filters.q || undefined,
              platform: filters.platform,
              status: filters.status,
              limit: SOURCES_PAGE,
              offset: filters.offset,
            },
          },
        }),
      ),
    placeholderData: (previous) => previous,
  });
}

export function useSupplySource(id: string | null) {
  return useQuery({
    queryKey: [ROOT, 'source', id ?? ''] as const,
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/supply/sources/{source_id}', {
          params: { path: { source_id: id ?? '' } },
        }),
      ),
  });
}

export function useSupplyRuns() {
  return useQuery({
    queryKey: [ROOT, 'runs'] as const,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/supply/runs')),
  });
}

export function useSupplyBudget() {
  return useQuery({
    queryKey: [ROOT, 'budget'] as const,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/supply/budget')),
  });
}

export function usePlatformRanking() {
  return useQuery({
    queryKey: [ROOT, 'platforms'] as const,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/supply/platforms')),
  });
}

export function useSwitchSource() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: { id: string; enabled: boolean; reason: string }) =>
      unwrap(
        await staffApi.PATCH('/v1/staff/supply/sources/{source_id}', {
          params: { path: { source_id: input.id } },
          body: { enabled: input.enabled, reason: input.reason },
        }),
      ),
    onSuccess: () => invalidate(client),
  });
}
