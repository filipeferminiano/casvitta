import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';

import { tripLabels, tripOptions } from './travel.fixtures.ts';
import { TripSearch } from './TripSearch.tsx';

const meta = { title: 'Domain/Travel' } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

const shortcuts = [
  { id: 'reveillon', label: 'Réveillon', checkin: '2026-12-27', checkout: '2027-01-02' },
  { id: 'carnaval', label: 'Carnaval 2027', checkin: '2027-02-05', checkout: '2027-02-10' },
  { id: 'pet', label: 'Aceita pet', filter: 'pet' },
];

const frame = (children: ReactNode) => <div className="max-w-5xl bg-fg p-6">{children}</div>;

/** VG2: empty. */
export const TripSearchEmpty: Story = {
  render: () =>
    frame(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today="2026-11-28"
        shortcuts={shortcuts}
        onSubmit={() => undefined}
      />,
    ),
};

/** VG3: filled (destination page). */
export const TripSearchFilled: Story = {
  render: () =>
    frame(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today="2026-11-28"
        defaultValue={{
          query: 'Gramado, RS',
          checkin: '2027-07-16',
          checkout: '2027-07-20',
          guests: 3,
        }}
        onSubmit={() => undefined}
      />,
    ),
};

/** Date error: submit to see the checkout message. */
export const TripSearchDateError: Story = {
  render: () =>
    frame(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today="2026-11-28"
        defaultValue={{ query: 'Gramado, RS', checkin: '2027-07-20', checkout: '2027-07-16' }}
        onSubmit={() => undefined}
      />,
    ),
  play: async ({ canvasElement }) => {
    canvasElement.querySelector<HTMLButtonElement>('button[type="submit"]')?.click();
  },
};
