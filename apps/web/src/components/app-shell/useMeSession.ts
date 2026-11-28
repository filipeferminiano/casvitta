'use client';

import { useQuery } from '@tanstack/react-query';

import { api } from '@/lib/api';
import { isLive } from '@/lib/live';

/** The signed-in session (`/v1/me`), shared by the shell's banner and analytics. */
export function useMeSession() {
  return useQuery({
    queryKey: ['me-session'],
    enabled: isLive('accounts'),
    staleTime: 60_000,
    queryFn: async () => (await api.GET('/v1/me')).data ?? null,
  });
}
