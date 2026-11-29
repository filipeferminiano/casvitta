import { Suspense } from 'react';

import { TravelHostsScreen } from '@/screens/backoffice/TravelHostsScreen';

/** Viagens › Anfitriões: host verification (no mockup, see DEVIATIONS.md). */
export default function TravelHostsPage() {
  return (
    <Suspense>
      <TravelHostsScreen />
    </Suspense>
  );
}
