import type { TripSearchLabels, TripSearchOption } from './TripSearch.tsx';

/** pt-BR copy for stories and tests (the app reads its own from the message catalog). */
export const tripLabels: TripSearchLabels = {
  destination: 'Destino',
  destinationPlaceholder: 'Cidade, praia ou região',
  checkin: 'Entrada',
  checkout: 'Saída',
  guests: 'Hóspedes',
  guestsOption: (n) => (n === 1 ? '1 hóspede' : `${n} hóspedes`),
  submit: 'Buscar hospedagem',
  shortcuts: 'Atalhos:',
  dateMissing: 'Escolha as duas datas, ou nenhuma para ver tudo.',
  dateOrder: 'A saída precisa ser depois da entrada. Escolha outra data de saída.',
  datePast: 'Essa data já passou. Escolha uma entrada a partir de hoje.',
};

export const tripOptions: TripSearchOption[] = [
  { value: 'rs/gramado', label: 'Gramado, RS' },
  { value: 'sp/ubatuba', label: 'Ubatuba, SP' },
  { value: 'sc/florianopolis', label: 'Florianópolis, SC' },
  { value: 'pe/porto-de-galinhas', label: 'Porto de Galinhas, PE' },
];
