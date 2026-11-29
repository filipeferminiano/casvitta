/** Backoffice: Casvitta Viagens host verification queue (travel.hosts.view / .verify). */
import type { components } from '@casvitta/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { API_PATH } from '@/lib/api';
import { staffApi, unwrap } from '@/lib/staff-api';

type S = components['schemas'];
export type HostTab = 'in_review' | 'verified' | 'rejected' | 'all';
export type StaffHostItem = S['HostQueueItem'];
export type StaffHostDetail = S['StaffHostDetail'];
export type HostCheckKey = S['HostCheck'];

const KEY = ['staff', 'travel-hosts'] as const;

export function useStaffTravelHosts(tab: HostTab, enabled = true) {
  return useQuery({
    queryKey: [...KEY, tab],
    queryFn: async () =>
      unwrap(await staffApi.GET('/v1/staff/travel/hosts', { params: { query: { tab } } })),
    enabled,
  });
}

export function useStaffTravelHost(id: string | null) {
  return useQuery({
    queryKey: [...KEY, 'detail', id],
    queryFn: async () =>
      unwrap(
        await staffApi.GET('/v1/staff/travel/hosts/{host_id}', {
          params: { path: { host_id: id ?? '' } },
        }),
      ),
    enabled: Boolean(id),
  });
}

export function useDecideHostCheck(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      check: HostCheckKey;
      status: 'valid' | 'invalid';
      reason?: string;
    }) =>
      unwrap(
        await staffApi.POST('/v1/staff/travel/hosts/{host_id}/checks', {
          params: { path: { host_id: id } },
          body,
        }),
      ),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: KEY });
    },
  });
}

/** Opens in a new tab; the API audits every opening. */
export const hostDocumentUrl = (hostId: string, documentId: string) =>
  `${API_PATH}/v1/staff/travel/hosts/${hostId}/documents/${documentId}`;
