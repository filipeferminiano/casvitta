'use client';

import type { components } from '@casvitta/api-client';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { downloadCsv, staffApi, unwrap } from '@/lib/staff-api';

/** Broker prospecting (BO17-BO22) data for the backoffice. The API enforces every permission. */

export type ImportJob = components['schemas']['ImportJobOut'];
export type ImportSourceKind = components['schemas']['ImportSourceKind'];
export type DuplicateDecision = components['schemas']['DuplicateDecision'];
export type ImportDuplicate = components['schemas']['DuplicateOut'];
export type ImportSuggestion = components['schemas']['SuggestionOut'];

/** The import runs in steps on the server; the screen calls "run" again until it finishes. */
export const RUNNING_STATES: ImportJob['status'][] = ['running'];
export const OPEN_STATES: ImportJob['status'][] = ['uploaded', 'mapped', 'running', 'failed'];

const ROOT = 'prospecting';
export const prospectingKeys = {
  imports: [ROOT, 'imports'] as const,
  importJob: (id: string) => [ROOT, 'imports', id] as const,
  duplicates: (id: string, offset: number) => [ROOT, 'imports', id, 'duplicates', offset] as const,
  suggestions: (id: string, offset: number) =>
    [ROOT, 'imports', id, 'suggestions', offset] as const,
};

function invalidateImports(client: QueryClient) {
  return client.invalidateQueries({ queryKey: prospectingKeys.imports });
}

export function useImports() {
  return useQuery({
    queryKey: prospectingKeys.imports,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/prospecting/imports')),
  });
}

export function useImportJob(id: string | null) {
  return useQuery({
    queryKey: prospectingKeys.importJob(id ?? ''),
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/prospecting/imports/{job_id}', {
          params: { path: { job_id: id ?? '' } },
        }),
      ),
  });
}

export function useImportDuplicates(id: string | null, offset: number, enabled: boolean) {
  return useQuery({
    queryKey: prospectingKeys.duplicates(id ?? '', offset),
    enabled: id !== null && enabled,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/prospecting/imports/{job_id}/duplicates', {
          params: { path: { job_id: id ?? '' }, query: { offset } },
        }),
      ),
  });
}

export function useImportSuggestions(id: string | null, offset: number, enabled: boolean) {
  return useQuery({
    queryKey: prospectingKeys.suggestions(id ?? '', offset),
    enabled: id !== null && enabled,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/prospecting/imports/{job_id}/suggestions', {
          params: { path: { job_id: id ?? '' }, query: { offset } },
        }),
      ),
  });
}

const asForm = (body: unknown) => body as FormData;

export type UploadInput = { file: File; sourceKind: ImportSourceKind; sourceLabel: string };

export function useUploadImport() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ file, sourceKind, sourceLabel }: UploadInput) => {
      const form = new FormData();
      form.append('file', file);
      form.append('source_kind', sourceKind);
      form.append('source_label', sourceLabel);
      return unwrap(
        await staffApi.POST('/v1/staff/prospecting/imports', {
          body: asForm(form) as never,
          bodySerializer: asForm,
        }),
      );
    },
    onSuccess: (job) => {
      client.setQueryData(prospectingKeys.importJob(job.id), job);
      return invalidateImports(client);
    },
  });
}

/** Every write returns the job; it replaces the cached copy and refreshes the lists. */
function useJobWrite<TInput>(write: (input: TInput) => Promise<ImportJob>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: write,
    onSuccess: (job) => {
      client.setQueryData(prospectingKeys.importJob(job.id), job);
      return client.invalidateQueries({ queryKey: [ROOT, 'imports'] });
    },
  });
}

export function useMapImport() {
  return useJobWrite(
    async (input: { id: string; mapping: Record<string, string>; allInSaoPaulo: boolean }) =>
      unwrap(
        await staffApi.PUT('/v1/staff/prospecting/imports/{job_id}/mapping', {
          params: { path: { job_id: input.id } },
          body: { mapping: input.mapping, all_in_sao_paulo: input.allInSaoPaulo, default_uf: 'SP' },
        }),
      ),
  );
}

export function useDecideDuplicates() {
  return useJobWrite(
    async (input: {
      id: string;
      all?: DuplicateDecision;
      items?: { line: number; decision: DuplicateDecision }[];
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/imports/{job_id}/decisions', {
          params: { path: { job_id: input.id } },
          body: { all: input.all ?? null, items: input.items ?? [] },
        }),
      ),
  );
}

export function useLinkAgency() {
  return useJobWrite(async (input: { id: string; line: number; accept: boolean }) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/imports/{job_id}/links', {
        params: { path: { job_id: input.id } },
        body: { line: input.line, accept: input.accept },
      }),
    ),
  );
}

export function useCancelImport() {
  return useJobWrite(async (id: string) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/imports/{job_id}/cancel', {
        params: { path: { job_id: id } },
      }),
    ),
  );
}

/** One server step (about 20 s of work). Returns the job; call again while it is running. */
export async function runImportStep(id: string): Promise<ImportJob> {
  return unwrap(
    await staffApi.POST('/v1/staff/prospecting/imports/{job_id}/run', {
      params: { path: { job_id: id } },
    }),
  );
}

export function downloadImportReport(id: string): Promise<void> {
  return downloadCsv(`/v1/staff/prospecting/imports/${id}/report.csv`, {});
}
