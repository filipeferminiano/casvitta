/**
 * Formatting for the bank listings (Imóveis da CAIXA). The bank's list is upper case without
 * accents ("AVENIDA DOS IPES FICTICIOS, N. 45, APTO 12"); we only change case and the "N."
 * marker, never the words, and never guess accents except for the city names below.
 */
import { formatBRL, formatBRLShort, formatDate, formatTime } from '@/lib/format';

const SMALL_WORDS = new Set(['de', 'da', 'do', 'das', 'dos', 'e', 'em', 'na', 'no']);
/** Unit markers kept lower case after a comma: "apto 31", "bl 2", "lt 4 qd 2". */
const UNIT_WORDS = new Set(['apto', 'ap', 'apt', 'bl', 'bloco', 'lt', 'qd', 'casa', 'cj', 'sala']);

/** Accented names of the cities with the most bank listings; others are title-cased. */
const CITY_NAMES: Record<string, string> = {
  'sao-paulo': 'São Paulo',
  'ribeirao-preto': 'Ribeirão Preto',
  'sao-jose-dos-campos': 'São José dos Campos',
  'sao-jose-do-rio-preto': 'São José do Rio Preto',
  'sao-bernardo-do-campo': 'São Bernardo do Campo',
  'santo-andre': 'Santo André',
  jundiai: 'Jundiaí',
  taubate: 'Taubaté',
  'mogi-das-cruzes': 'Mogi das Cruzes',
  'rio-de-janeiro': 'Rio de Janeiro',
  brasilia: 'Brasília',
  goiania: 'Goiânia',
  belem: 'Belém',
  maceio: 'Maceió',
  'sao-luis': 'São Luís',
  cuiaba: 'Cuiabá',
  florianopolis: 'Florianópolis',
  vitoria: 'Vitória',
  'joao-pessoa': 'João Pessoa',
  macapa: 'Macapá',
};

export function titleCase(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .map((word, i) =>
      i > 0 && SMALL_WORDS.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1),
    )
    .join(' ');
}

export function cityLabel(cityName: string, citySlug: string): string {
  return CITY_NAMES[citySlug] ?? titleCase(cityName);
}

/** "AVENIDA DOS IPES FICTICIOS, N. 45, APTO 12" -> "Avenida dos Ipes Ficticios, 45, apto 12". */
export function prettyAddress(raw: string): string {
  return raw
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part, i) => {
      if (i === 0) return titleCase(part);
      const noMarker = part.replace(/^N\.?\s*/i, '');
      if (/^s\/?n$/i.test(noMarker)) return 's/n';
      const words = noMarker.toLowerCase().split(/\s+/);
      if (UNIT_WORDS.has(words[0] ?? '') || /^\d/.test(noMarker)) return words.join(' ');
      return titleCase(noMarker);
    })
    .join(', ');
}

/** Our neighborhood name, or the bank's "Bairro" (often the district) in title case. */
export function placeLabel(listing: {
  neighborhood: { name: string } | null;
  neighborhood_raw: string | null;
}): string | null {
  if (listing.neighborhood) return listing.neighborhood.name;
  return listing.neighborhood_raw ? titleCase(listing.neighborhood_raw) : null;
}

/** "50.00" -> "50 m²"; "48.5" -> "48,5 m²". */
export function formatArea(value: string | number | null | undefined): string | null {
  if (value == null || value === '') return null;
  const n = typeof value === 'number' ? value : Number(value);
  if (!Number.isFinite(n) || n <= 0) return null;
  return `${new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 }).format(n)} m²`;
}

/** "2026-11-27" -> "27/11/2026" (date-only values, no time zone shift). */
export function formatIsoDate(isoDate: string): string {
  const [year, month, day] = isoDate.slice(0, 10).split('-');
  return `${day}/${month}/${year}`;
}

/** "2026-12-15T10:00:00-03:00" -> "15/12/2026 10h" (São Paulo time). */
export function formatEventAt(iso: string): { date: string; time: string; dayMonth: string } {
  const date = new Date(iso);
  const full = formatDate(date);
  return { date: full, time: formatTime(date), dayMonth: full.slice(0, 5) };
}

/** Cards use "R$ 214 mil"; the detail page uses the full amount. */
export function formatCardPrice(cents: number): string {
  return formatBRLShort(Math.round(cents / 100_000) * 100_000);
}

export function formatFullPrice(cents: number): string {
  return formatBRL(cents);
}

/** API size bands: "ate-50", "50-80", "80-120", "120-mais". */
export function parseAreaBand(
  band: string | null | undefined,
): { key: 'upTo' | 'between' | 'from'; min: number; max: number } | null {
  if (!band) return null;
  const upTo = /^ate-(\d+)$/.exec(band);
  if (upTo) return { key: 'upTo', min: 0, max: Number(upTo[1]) };
  const range = /^(\d+)-(\d+)$/.exec(band);
  if (range) return { key: 'between', min: Number(range[1]), max: Number(range[2]) };
  const from = /^(\d+)-mais$/.exec(band);
  if (from) return { key: 'from', min: Number(from[1]), max: 0 };
  return null;
}
