/**
 * The pt-BR message catalog. Areas with many strings keep their own file (merged here) so their
 * copy can change without touching the main catalog: `pt-BR.prospecting.json` (BO17-BO22) and
 * `pt-BR.backoffice-bank-listings.json` (BO23) and `pt-BR.backoffice-supply.json` (BO32 onwards).
 */
import ptBR from './pt-BR.json';
import bankListingsStaff from './pt-BR.backoffice-bank-listings.json';
import supplyStaff from './pt-BR.backoffice-supply.json';
import prospecting from './pt-BR.prospecting.json';

type Tree = { [key: string]: string | Tree };

function merge(base: Tree, extra: Tree): Tree {
  const out: Tree = { ...base };
  for (const [key, value] of Object.entries(extra)) {
    const current = out[key];
    if (typeof value === 'object' && typeof current === 'object') {
      out[key] = merge(current, value);
    } else if (current !== undefined) {
      throw new Error(`Message key defined twice: ${key}`);
    } else {
      out[key] = value;
    }
  }
  return out;
}

export const messages = merge(
  merge(merge(ptBR as Tree, prospecting as Tree), bankListingsStaff as Tree),
  supplyStaff as Tree,
) as typeof ptBR & typeof prospecting & typeof bankListingsStaff & typeof supplyStaff;
