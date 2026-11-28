import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { tripLabels, tripOptions } from './travel.fixtures.ts';
import { matchOption, TripSearch, validateDates } from './TripSearch.tsx';

const TODAY = '2026-11-28';

describe('TripSearch', () => {
  it('matches destinations ignoring accents and case, and by name alone', () => {
    expect(matchOption('florianopolis, sc', tripOptions)?.value).toBe('sc/florianopolis');
    expect(matchOption('  GRAMADO ', tripOptions)?.value).toBe('rs/gramado');
    expect(matchOption('rs/gramado', tripOptions)?.value).toBe('rs/gramado');
    expect(matchOption('Canela', tripOptions)).toBeNull();
    expect(matchOption('', tripOptions)).toBeNull();
  });

  it('validates dates: optional, never past, at least one night', () => {
    expect(validateDates('', '', TODAY, tripLabels)).toEqual({});
    expect(validateDates('2026-11-27', '2026-11-30', TODAY, tripLabels).checkin).toBe(
      tripLabels.datePast,
    );
    expect(validateDates('2027-07-16', '', TODAY, tripLabels).checkout).toBe(
      tripLabels.dateMissing,
    );
    expect(validateDates('2027-07-16', '2027-07-16', TODAY, tripLabels).checkout).toBe(
      tripLabels.dateOrder,
    );
    expect(validateDates('2027-07-16', '2027-07-20', TODAY, tripLabels)).toEqual({});
  });

  it('submits a matched destination with dates, guests and filters', async () => {
    const onSubmit = vi.fn();
    render(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today={TODAY}
        shortcuts={[
          { id: 'reveillon', label: 'Réveillon', checkin: '2026-12-27', checkout: '2027-01-02' },
          { id: 'pet', label: 'Aceita pet', filter: 'pet' },
        ]}
        onSubmit={onSubmit}
      />,
    );
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Destino'), 'Ubatuba');
    await user.click(screen.getByRole('button', { name: 'Réveillon' }));
    await user.click(screen.getByRole('button', { name: 'Aceita pet' }));
    expect(screen.getByRole('button', { name: 'Aceita pet' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await user.selectOptions(screen.getByLabelText('Hóspedes'), '6');
    await user.click(screen.getByRole('button', { name: 'Buscar hospedagem' }));
    expect(onSubmit).toHaveBeenCalledWith({
      query: 'Ubatuba',
      match: { value: 'sp/ubatuba', label: 'Ubatuba, SP' },
      checkin: '2026-12-27',
      checkout: '2027-01-02',
      guests: 6,
      filters: ['pet'],
    });
  });

  it('shows the date error on the field and does not search', async () => {
    const onSubmit = vi.fn();
    render(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today={TODAY}
        defaultValue={{ query: 'Gramado, RS', checkin: '2027-07-20', checkout: '2027-07-16' }}
        onSubmit={onSubmit}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Buscar hospedagem' }));
    expect(onSubmit).not.toHaveBeenCalled();
    const checkout = screen.getByLabelText('Saída');
    expect(checkout).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText(tripLabels.dateOrder)).toBeInTheDocument();
  });

  it('shows the error the page returns for an unknown destination', async () => {
    render(
      <TripSearch
        labels={tripLabels}
        options={tripOptions}
        today={TODAY}
        onSubmit={({ match }) => (match ? undefined : 'Escolha um destino da lista.')}
      />,
    );
    await userEvent.type(screen.getByLabelText('Destino'), 'Atlântida');
    await userEvent.click(screen.getByRole('button', { name: 'Buscar hospedagem' }));
    expect(screen.getByLabelText('Destino')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText('Escolha um destino da lista.')).toBeInTheDocument();
  });
});
