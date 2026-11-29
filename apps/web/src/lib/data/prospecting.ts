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

// ------------------------------------------------------------------ queue (BO17) and 360 (BO18)

export type QueueOut = components['schemas']['QueueOut'];
export type QueueItem = components['schemas']['ProspectQueueItem'];
export type Quadrant = components['schemas']['Quadrant'];
export type ProspectOut = components['schemas']['ProspectOut'];
export type LoggableEvent = components['schemas']['EventIn']['type'];
export type EventChannel = NonNullable<components['schemas']['EventIn']['channel']>;
export type ManualField = components['schemas']['ManualFactIn']['field'];

export type QueueFilters = {
  quadrant: Quadrant;
  insufficient?: boolean;
  mine?: boolean;
  neighborhood?: string;
  kind?: 'pf' | 'pj';
  creci?: 'pending' | 'confirmed';
  listings_min?: number;
  owner?: string;
  last_contact?: 'never' | '7d' | '30d' | 'older';
  q?: string;
  holdout?: boolean;
  offset?: number;
};

const queueKeys = {
  queue: (f: QueueFilters) => [ROOT, 'queue', f] as const,
  prospect: (id: string) => [ROOT, 'prospect', id] as const,
};

export function useQueue(filters: QueueFilters) {
  return useQuery({
    queryKey: queueKeys.queue(filters),
    queryFn: async () =>
      unwrap(await staffApi.GET('/v1/staff/prospecting/queue', { params: { query: filters } })),
    placeholderData: (previous) => previous,
  });
}

/** Opening a prospect is audited server-side. */
export function useProspect(id: string | null) {
  return useQuery({
    queryKey: queueKeys.prospect(id ?? ''),
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/prospecting/prospects/{prospect_id}', {
          params: { path: { prospect_id: id ?? '' } },
        }),
      ),
  });
}

/** Writes refresh the queue and the open prospect. */
function useProspectWrite<TInput, TOut>(write: (input: TInput) => Promise<TOut>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: write,
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [ROOT, 'queue'] }),
        client.invalidateQueries({ queryKey: [ROOT, 'prospect'] }),
      ]),
  });
}

export function useAddProspectNote() {
  return useProspectWrite(async ({ id, body }: { id: string; body: string }) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/notes', {
        params: { path: { prospect_id: id } },
        body: { body },
      }),
    ),
  );
}

export function useCreateProspectTask() {
  return useProspectWrite(
    async ({ id, title, dueAt }: { id: string; title: string; dueAt: string | null }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/tasks', {
          params: { path: { prospect_id: id } },
          body: { title, due_at: dueAt, owner_staff_id: null },
        }),
      ),
  );
}

export function useCompleteProspectTask() {
  return useProspectWrite(async (taskId: string) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/tasks/{task_id}/complete', {
        params: { path: { task_id: taskId } },
      }),
    ),
  );
}

export function useLogProspectEvent() {
  return useProspectWrite(
    async (input: {
      id: string;
      type: LoggableEvent;
      channel: EventChannel | null;
      note: string;
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/events', {
          params: { path: { prospect_id: input.id } },
          body: { type: input.type, channel: input.channel, note: input.note || null, at: null },
        }),
      ),
  );
}

export function useAssignProspects() {
  return useProspectWrite(async (input: { ids: string[]; ownerId: string | null }) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/queue/assign', {
        body: { prospect_ids: input.ids, owner_staff_id: input.ownerId },
      }),
    ),
  );
}

export function useParkProspects() {
  return useProspectWrite(async (input: { ids: string[]; reason: string }) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/queue/park', {
        body: { prospect_ids: input.ids, reason: input.reason },
      }),
    ),
  );
}

export function useSetQuadrant() {
  return useProspectWrite(
    async (input: { id: string; quadrant: Quadrant | null; reason: string }) =>
      unwrap(
        await staffApi.PUT('/v1/staff/prospecting/prospects/{prospect_id}/quadrant', {
          params: { path: { prospect_id: input.id } },
          body: { quadrant: input.quadrant, reason: input.reason },
        }),
      ),
  );
}

export function useSuppressProspect() {
  return useProspectWrite(
    async (input: {
      id: string;
      scope: 'channel' | 'all';
      channel: 'email' | 'whatsapp' | 'phone' | null;
      reason: string;
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/suppress', {
          params: { path: { prospect_id: input.id } },
          body: { scope: input.scope, channel: input.channel, reason: input.reason },
        }),
      ),
  );
}

export function useReviewEnrichment() {
  return useProspectWrite(
    async (input: { id: string; recordId: string; decision: 'confirmed' | 'rejected' }) =>
      unwrap(
        await staffApi.POST(
          '/v1/staff/prospecting/prospects/{prospect_id}/enrichment/{record_id}/review',
          {
            params: { path: { prospect_id: input.id, record_id: input.recordId } },
            body: { decision: input.decision },
          },
        ),
      ),
  );
}

export function useAddEnrichment() {
  return useProspectWrite(
    async (input: {
      id: string;
      field: ManualField;
      value: number | string | boolean | Record<string, unknown>;
      sourceLabel: string;
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/enrichment', {
          params: { path: { prospect_id: input.id } },
          body: { field: input.field, value: input.value, source_label: input.sourceLabel },
        }),
      ),
  );
}

export function useRescoreProspect() {
  return useProspectWrite(async (id: string) =>
    unwrap(
      await staffApi.POST('/v1/staff/prospecting/prospects/{prospect_id}/rescore', {
        params: { path: { prospect_id: id } },
      }),
    ),
  );
}

/** Full value for this one request; needs a reason and a recent sign-in, and is audited. */
export async function revealProspectContact(id: string, contactPointId: string, reason: string) {
  return unwrap(
    await staffApi.POST(
      '/v1/staff/prospecting/prospects/{prospect_id}/contact-points/{contact_point_id}/reveal',
      {
        params: { path: { prospect_id: id, contact_point_id: contactPointId } },
        body: { reason },
      },
    ),
  );
}

// ------------------------------------------------------------------ crawls (CLAUDE.md §8.5)

export type ScrapeRun = components['schemas']['ScrapeRunOut'];
export type ScrapeMatch = components['schemas']['ScrapeMatchOut'];
export type ScrapeMatchDecision = components['schemas']['ScrapeMatchDecision'];

const scrapeKeys = {
  runs: [ROOT, 'scrape-runs'] as const,
  matches: [ROOT, 'scrape-matches'] as const,
};

export function useScrapeRuns() {
  return useQuery({
    queryKey: scrapeKeys.runs,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/prospecting/scrape-runs')),
  });
}

export function useScrapeMatches() {
  return useQuery({
    queryKey: scrapeKeys.matches,
    queryFn: async () => unwrap(await staffApi.GET('/v1/staff/prospecting/scrape-matches')),
  });
}

export function useDecideScrapeMatch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, decision }: { id: string; decision: ScrapeMatchDecision }) =>
      unwrap(
        await staffApi.POST('/v1/staff/prospecting/scrape-matches/{match_id}/decision', {
          params: { path: { match_id: id } },
          body: { decision },
        }),
      ),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: scrapeKeys.matches }),
        client.invalidateQueries({ queryKey: scrapeKeys.runs }),
        client.invalidateQueries({ queryKey: [ROOT, 'queue'] }),
      ]),
  });
}
