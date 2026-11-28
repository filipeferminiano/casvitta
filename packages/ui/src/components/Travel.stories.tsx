import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';

import { Badge } from './Badge.tsx';
import { AvailabilityCalendar, SourceBadge, StayCard, StayPriceBox } from './StayCards.tsx';
import { calendarLabels, tripLabels, tripOptions } from './travel.fixtures.ts';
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

const KINDS = [
  ['verified_host', 'Anfitrião verificado'],
  ['inn_cadastur', 'Pousada · Cadastur'],
  ['owner', 'Proprietário verificado'],
  ['manager', 'Gestora · CNPJ'],
  ['partner', 'Parceiro externo'],
] as const;

/** Board 11 · SourceBadge: the five kinds. */
export const SourceBadges: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      {KINDS.map(([kind, label]) => (
        <SourceBadge key={kind} kind={kind}>
          {label}
        </SourceBadge>
      ))}
    </div>
  ),
};

/** VG4 cards: nightly, total for the dates, sponsored, package with availability. */
export const StayCards: Story = {
  render: () => (
    <div className="grid max-w-5xl grid-cols-3 gap-4">
      <StayCard
        href="#"
        title="Chalé com lareira e vista"
        place="Planalto · Gramado"
        specs="2 quartos · até 5 hóspedes"
        source={<SourceBadge kind="verified_host">Anfitrião verificado</SourceBadge>}
        price="R$ 690"
        priceUnit="/ noite"
        host={
          <span className="flex items-center gap-1.5">
            Ana Prado <Badge variant="creci">CRECI-RS 99.001-F</Badge>
          </span>
        }
        footer="Pedido pelo WhatsApp"
        photoLabel="Foto da hospedagem"
      />
      <StayCard
        href="#"
        title="Pousada Exemplo · quarto família"
        place="Centro · Gramado"
        specs="1 quarto · até 4 hóspedes"
        source={<SourceBadge kind="inn_cadastur">Pousada · Cadastur</SourceBadge>}
        badges={<Badge variant="sponsored">Patrocinado</Badge>}
        price="R$ 2.080"
        priceUnit="total · 4 noites"
        host="Pousada Exemplo Ltda."
        photoLabel="Foto da hospedagem"
      />
      <StayCard
        href="#"
        title="Casa em condomínio com piscina"
        place="Toninhas · Ubatuba"
        specs="3 quartos · até 8 hóspedes"
        source={<SourceBadge kind="verified_host">Anfitrião verificado</SourceBadge>}
        price="R$ 6.900"
        priceUnit="/ pacote 6 noites"
        host="Renato Lima"
        footer={<strong>Últimas datas</strong>}
        photoLabel="Foto da hospedagem"
      />
    </div>
  ),
};

/** TP3 · StayPriceBox, WhatsApp state. */
export const PriceBoxWhatsApp: Story = {
  render: () => (
    <StayPriceBox
      className="max-w-sm"
      amount="R$ 6.900"
      caption="pacote Réveillon · 6 noites"
      rows={[
        { key: 'p', label: 'Pacote Réveillon', value: 'R$ 6.900' },
        { key: 'c', label: 'Taxa de limpeza', value: 'R$ 250' },
        { key: 'x', label: 'Taxa de turismo', value: 'Não informado' },
      ]}
      total={{ key: 't', label: 'Total', value: 'R$ 7.150' }}
      after={[{ key: 'd', label: 'Caução (devolvida)', value: 'R$ 1.000' }]}
      note="A mensagem já vai com o código CV-U124, as datas e o número de hóspedes."
    />
  ),
};

/** TP3 · calendar: taken nights struck through, the guest's nights filled. */
export const Calendar: Story = {
  render: () => (
    <AvailabilityCalendar
      className="max-w-3xl"
      months={[
        { year: 2026, month: 12 },
        { year: 2027, month: 1 },
      ]}
      blocked={[
        { starts_on: '2026-12-12', ends_on: '2026-12-13' },
        { starts_on: '2027-01-03', ends_on: '2027-01-10' },
      ]}
      selected={{ checkin: '2026-12-27', checkout: '2027-01-02' }}
      today="2026-11-28"
      labels={calendarLabels}
    />
  ),
};
