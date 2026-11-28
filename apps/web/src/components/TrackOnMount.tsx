'use client';

import { useEffect, useRef } from 'react';

import { track, type TrackEvent } from '@/lib/analytics';

/**
 * Sends one analytics event when a server-rendered page shows (view_search_results, view_item…).
 * `eventKey` changes when the page's content changes without a remount (new search).
 */
export function TrackOnMount({ event, eventKey }: { event: TrackEvent; eventKey?: string }) {
  const sent = useRef<string | null>(null);
  const key = eventKey ?? JSON.stringify(event);
  useEffect(() => {
    if (sent.current === key) return;
    sent.current = key;
    track(event);
  }, [event, key]);
  return null;
}
