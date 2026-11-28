/**
 * Legal statements shown on Casvitta Viagens pages, each with its source. The owner confirms them
 * before launch (docs/research/travel-sources.md §3): `verified_at` stays null until then, and the
 * travel pages stay behind the launch flags (TRAVEL_PUBLIC + the 'travel' live area) while any
 * statement in use is unconfirmed. The text lives in the message catalog (travel.legal.*).
 */
export type LegalStatement = {
  /** Message key under `travel.legal`. */
  key: string;
  source: string;
  /** dd/MM/yyyy when the owner confirmed it; null = not confirmed. */
  verified_at: string | null;
};

export const LEGAL_STATEMENTS = {
  temporada_advance_rent: {
    key: 'temporada_advance_rent',
    source:
      'Lei 8.245/1991, arts. 48 e 49 (exceção ao art. 20): https://www.planalto.gov.br/ccivil_03/leis/l8245.htm',
    verified_at: null,
  },
  condo_short_term: {
    key: 'condo_short_term',
    source:
      'Código Civil art. 1.351 (Lei 14.405/2022); STJ REsp 2.121.055 (2ª Seção, 07/05/2026); STJ Tema 1.443 (afetado em 09/2026, sem tese)',
    verified_at: null,
  },
} as const satisfies Record<string, LegalStatement>;

export type LegalStatementKey = keyof typeof LEGAL_STATEMENTS;

export const unconfirmedStatements = (): LegalStatementKey[] =>
  (Object.keys(LEGAL_STATEMENTS) as LegalStatementKey[]).filter(
    (key) => LEGAL_STATEMENTS[key].verified_at === null,
  );
