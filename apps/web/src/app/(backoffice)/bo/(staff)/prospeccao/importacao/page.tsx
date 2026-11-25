import { Suspense } from 'react';

import { ImportScreen } from '@/screens/backoffice/prospecting/ImportScreen';

export default function ProspectImportPage() {
  return (
    <Suspense>
      <ImportScreen />
    </Suspense>
  );
}
