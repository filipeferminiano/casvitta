import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { AvailabilityCalendar, SourceBadge, StayCard, StayPriceBox } from './StayCards.tsx';
import { calendarLabels, tripLabels, tripOptions } from './travel.fixtures.ts';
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

describe('stay components', () => {
  it('SourceBadge tints partners apart from verified hosts', () => {
    render(
      <>
        <SourceBadge kind="verified_host">Anfitrião verificado</SourceBadge>
        <SourceBadge kind="partner">Parceiro externo</SourceBadge>
      </>,
    );
    expect(screen.getByText('Parceiro externo').className).toContain('bg-attention-subtle');
    expect(screen.getByText('Anfitrião verificado').className).not.toContain('attention');
  });

  it('StayCard is one link named by the title, with analytics attributes', () => {
    render(
      <StayCard
        href="/viajar/hospedagem/CV-G101"
        title="Chalé com lareira e vista"
        place="Planalto · Gramado"
        specs="2 quartos · até 5 hóspedes"
        source={<SourceBadge kind="verified_host">Anfitrião verificado</SourceBadge>}
        price="R$ 690"
        priceUnit="/ noite"
        host="Ana Prado"
        photoLabel="Foto da hospedagem"
        linkProps={{ 'data-track': 'select_item' }}
      />,
    );
    const link = screen.getByRole('link');
    expect(link).toHaveAccessibleName('Chalé com lareira e vista');
    expect(link).toHaveAttribute('data-track', 'select_item');
    expect(screen.getByText('/ noite')).toBeInTheDocument(); // prices always show their period
  });

  it('StayPriceBox keeps the deposit out of the total', () => {
    render(
      <StayPriceBox
        amount="R$ 6.900"
        caption="pacote Réveillon · 6 noites"
        rows={[{ key: 'p', label: 'Pacote Réveillon', value: 'R$ 6.900' }]}
        total={{ key: 't', label: 'Total', value: 'R$ 7.150' }}
        after={[{ key: 'd', label: 'Caução (devolvida)', value: 'R$ 1.000' }]}
      />,
    );
    const terms = screen.getAllByRole('term').map((el) => el.textContent);
    expect(terms).toEqual(['Pacote Réveillon', 'Total', 'Caução (devolvida)']);
  });

  it('AvailabilityCalendar never shows states by color alone', () => {
    const { container } = render(
      <AvailabilityCalendar
        months={[{ year: 2026, month: 12 }]}
        blocked={[{ starts_on: '2026-12-12', ends_on: '2026-12-13' }]}
        selected={{ checkin: '2026-12-27', checkout: '2027-01-02' }}
        today="2026-11-28"
        labels={calendarLabels}
      />,
    );
    const day = (iso: string) => container.querySelector(`[data-day="${iso}"]`)!;
    expect(day('2026-12-12')).toHaveAttribute('data-state', 'taken');
    expect(day('2026-12-12')).toHaveTextContent('12, ocupado');
    expect(day('2026-12-27')).toHaveTextContent('27, suas datas');
    expect(day('2026-12-31')).toHaveAttribute('data-state', 'selected');
    expect(day('2026-12-26')).toHaveAttribute('data-state', 'free');
    // December 2026 starts on a Tuesday: two empty cells first.
    const firstRow = screen.getAllByRole('row')[1]!;
    expect(firstRow.querySelectorAll('td')[2]).toHaveAttribute('data-day', '2026-12-01');
  });
});
