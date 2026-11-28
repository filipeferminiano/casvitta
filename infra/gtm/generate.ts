/**
 * Regenerates the GTM container import (casvitta-app-events.json) from the event registry in
 * apps/web/src/lib/analytics-events.ts:
 *
 *   node infra/gtm/generate.ts && pnpm exec prettier --write infra/gtm/casvitta-app-events.json
 *
 * Rebuilds the "App events" trigger regex, one Data Layer Variable per param ("DLV - <param>")
 * and the "GA4 - App events" parameter mappings. Everything else in the file (account, container,
 * the Google tag, ids of existing variables) is kept, so a Merge import only adds or updates.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { EVENT_PARAMS } from '../../apps/web/src/lib/analytics-events.ts';

type Param = { type: string; key: string; value?: string; list?: unknown[]; map?: Param[] };
type Variable = {
  accountId: string;
  containerId: string;
  variableId: string;
  name: string;
  type: string;
  parameter: Param[];
};
type Container = {
  exportFormatVersion: number;
  containerVersion: {
    accountId: string;
    containerId: string;
    tag: { name: string; parameter: Param[] }[];
    trigger: { name: string; customEventFilter: { parameter: Param[] }[] }[];
    variable: Variable[];
  };
};

const FILE = fileURLToPath(new URL('./casvitta-app-events.json', import.meta.url));
const DLV = 'DLV - ';

export function build(container: Container, events: Record<string, readonly string[]>): Container {
  const version = container.containerVersion;
  const names = Object.keys(events);
  const params = [...new Set(Object.values(events).flat())];

  const trigger = version.trigger.find((t) => t.name === 'App events');
  const regex = trigger?.customEventFilter[0]?.parameter.find((p) => p.key === 'arg1');
  if (!regex) throw new Error('trigger "App events" not found');
  regex.value = `^(${names.join('|')})$`;

  const existing = new Map(version.variable.map((v) => [v.name, v]));
  let nextId = Math.max(...version.variable.map((v) => Number(v.variableId))) + 1;
  const others = version.variable.filter((v) => !v.name.startsWith(DLV));
  const dlvs = params.map((param): Variable => {
    const name = `${DLV}${param}`;
    const found = existing.get(name);
    if (found) return found;
    return {
      accountId: version.accountId,
      containerId: version.containerId,
      variableId: String(nextId++),
      name,
      type: 'v',
      parameter: [
        { type: 'INTEGER', key: 'dataLayerVersion', value: '2' },
        { type: 'BOOLEAN', key: 'setDefaultValue', value: 'false' },
        { type: 'TEMPLATE', key: 'name', value: param },
      ],
    };
  });
  version.variable = [...others, ...dlvs];

  const tag = version.tag.find((t) => t.name === 'GA4 - App events');
  const table = tag?.parameter.find((p) => p.key === 'eventSettingsTable');
  if (!table) throw new Error('tag "GA4 - App events" not found');
  table.list = params.map((param) => ({
    type: 'MAP',
    map: [
      { type: 'TEMPLATE', key: 'parameter', value: param },
      { type: 'TEMPLATE', key: 'parameterValue', value: `{{${DLV}${param}}}` },
    ],
  }));
  return container;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const container = JSON.parse(readFileSync(FILE, 'utf8')) as Container;
  const out = build(container, EVENT_PARAMS);
  writeFileSync(FILE, `${JSON.stringify(out, null, 2)}\n`);
  const v = out.containerVersion;
  console.log(
    `GTM container: ${Object.keys(EVENT_PARAMS).length} events, ${v.variable.length} variables`,
  );
}
