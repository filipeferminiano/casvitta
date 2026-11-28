/**
 * Privacy guards for analytics params (docs/analytics.md): no emails, phones, CPF/CNPJ, Cadastur
 * numbers or exact dates ever reach the dataLayer.
 */

/** Query params that carry exact trip dates: dropped from page_view URLs. */
const DATE_PARAMS = ['entrada', 'saida'];

/** The URL (absolute or a path with query) without the trip dates. */
export function redactUrl(url: string): string {
  const absolute = /^https?:\/\//.test(url);
  const parsed = new URL(url, 'http://redact.invalid');
  for (const key of DATE_PARAMS) parsed.searchParams.delete(key);
  const path = parsed.pathname + parsed.search + parsed.hash;
  return absolute ? parsed.origin + path : path;
}

const PATTERNS: [string, RegExp][] = [
  ['email', /[^\s@]+@[^\s@]+\.[^\s@]+/],
  ['cpf', /\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b/],
  ['cnpj', /\b\d{2}\.?\d{3}\.?\d{3}\/?\d{4}-?\d{2}\b/],
  // (11) 92740-8912, 11927408912, +55 11 92740-8912
  ['phone', /(\+?55[\s-]?)?\(?\b\d{2}\)?[\s-]?9?\d{4}[\s-]?\d{4}\b/],
  // Cadastur and other document numbers: any run of 9 or more digits.
  ['document', /\d{9,}/],
  ['date', /\b\d{4}-\d{2}-\d{2}\b|\b\d{2}\/\d{2}\/\d{4}\b/],
];

/** Names of the params (with the pattern found) that look like personal data or exact dates. */
export function personalDataIn(params: Record<string, unknown>): string[] {
  const found: string[] = [];
  for (const [key, value] of Object.entries(params)) {
    if (typeof value !== 'string') continue;
    for (const [kind, pattern] of PATTERNS) {
      if (pattern.test(value)) found.push(`${key}:${kind}`);
    }
  }
  return found;
}
