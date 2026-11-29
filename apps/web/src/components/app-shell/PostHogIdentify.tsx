'use client';

import { useEffect } from 'react';

import { identifyBroker } from '@/lib/posthog';

import { useMeSession } from './useMeSession';

/**
 * Broker OS: tells PostHog who is signed in (user id) and which workspace they act for, so
 * usage, funnels and retention count per broker and per account. Ids and plan facts only.
 */
export function PostHogIdentify() {
  const me = useMeSession();
  const data = me.data;
  useEffect(() => {
    if (!data) return;
    void identifyBroker({
      userId: data.user.id,
      workspaceId: data.workspace.id,
      plan: data.workspace.plan,
      isDemo: data.workspace.is_demo,
      creciStatus: data.broker?.creci_status ?? 'missing',
      viewingAs: data.viewing_as ?? null,
    });
  }, [data]);
  return null;
}
