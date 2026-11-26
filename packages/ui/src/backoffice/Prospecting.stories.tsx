import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';

import { Button } from '../components/Button.tsx';
import { Callout } from '../components/Callout.tsx';
import { Panel } from '../components/Panel.tsx';
import { EmptyState, LoadingState } from '../components/States.tsx';
import { TooltipProvider } from '../components/Tooltip.tsx';
import { BackofficePageHeader } from './BackofficeShell.tsx';
import {
  ActorBadge,
  EnrichmentSourceTable,
  NeedsYouStrip,
  QuadrantPill,
  QuadrantTabs,
  ScoreBreakdownTable,
  ScorePair,
  WhyHere,
  type QuadrantKey,
} from './Prospecting.tsx';
import { Frame } from './story-frame.tsx';

const meta = {
  title: 'Backoffice/BO17–BO18 · Prospecção',
  parameters: { layout: 'fullscreen' },
  decorators: [
    (Story) => (
      <TooltipProvider>
        <Story />
      </TooltipProvider>
    ),
  ],
} satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

// Demo data (is_demo) from docs/mockups/backoffice/17-prospecting-queue and 18-prospect-360.
const LABELS = {
  p: 'Potencial',
  e: 'Engajamento',
  coverage: (pct: string) => `dados ${pct}`,
  insufficient: 'dados insuficientes',
};
const QUADRANT_LABEL: Record<QuadrantKey, string> = {
  close_now: 'Fechar agora',
  win_attention: 'Conquistar atenção',
  self_serve: 'Autoatendimento',
  park: 'Estacionar',
};
const ROWS = [
  {
    name: 'Luciana Prates',
    creci: 'CRECI-SP 198.204-F',
    p: 79,
    e: 74,
    prio: '58,5',
    last: 'nunca',
    next: 'Primeiro contato',
    cov: 1,
  },
  {
    name: 'Marina Okada',
    creci: 'CRECI-SP 214.583-F',
    p: 82,
    e: 61,
    prio: '50,0',
    last: 'há 4 dias · Telefone',
    next: 'Demo com Marina · 26/11 15h',
    cov: 1,
  },
  {
    name: 'Imobiliária Cedro',
    creci: 'CRECI-SP 28.115-J',
    p: 88,
    e: 64,
    prio: '56,3',
    last: 'há 6 dias · E-mail',
    next: 'Ligação do fundador',
    cov: 0.9,
  },
  {
    name: 'André Kato',
    creci: 'CRECI-SP 176.330-F',
    p: 71,
    e: 69,
    prio: '49,0',
    last: 'há 2 dias · E-mail',
    next: 'Acompanhar',
    cov: 0.65,
  },
];

function Queue({ readOnly, banner }: { readOnly?: boolean; banner?: 'stale' | 'reach' }) {
  const [tab, setTab] = useState('close_now');
  return (
    <Frame current="prospectingQueue">
      <div className="flex flex-col gap-5">
        <BackofficePageHeader
          title="Prospecção"
          aside={readOnly ? null : <Button variant="secondary">Importar base CRECI</Button>}
        />
        <p className="type-body-s">
          <strong>Hoje:</strong> 24 na fila de Fechar agora · 12 respostas para tratar · 31 de 50
          envios de WhatsApp usados · 19 restantes · 12 de 80 envios de E-mail usados · 68 restantes
        </p>
        {banner === 'stale' ? (
          <Callout tone="attention" title="Pontuação desatualizada">
            As pontuações não foram atualizadas esta noite. A fila funciona com as notas de 24/11
            4h10. Tentaremos de novo às 12h.
          </Callout>
        ) : null}
        {banner === 'reach' ? (
          <Callout tone="attention" title="Modo alcance ligado">
            A ordem da fila ignora a previsão de engajamento: vale o alcance e depois um sorteio,
            até a próxima revisão do modelo.
          </Callout>
        ) : null}
        <NeedsYouStrip
          label="Precisa de você"
          items={[
            { key: 'r', title: '12 respostas esperando você', detail: '3 chegaram ontem à noite' },
            { key: 't', title: '5 tarefas vencem hoje', detail: '2 demonstrações confirmadas' },
            {
              key: 'm',
              title: '7 correspondências para revisar',
              detail: 'confiança abaixo de 0,70',
            },
            {
              key: 'i',
              title: '39 corretores com dados insuficientes',
              detail: 'sem quadrante até alguém revisar',
              action: { label: 'abrir', onClick: () => undefined },
            },
          ]}
        />
        <QuadrantTabs
          label="Quadrantes"
          panelId="story-panel"
          current={tab}
          onChange={setTab}
          tabs={[
            { key: 'close_now', label: 'Fechar agora', count: '142' },
            { key: 'win_attention', label: 'Conquistar atenção', count: '486' },
            { key: 'self_serve', label: 'Autoatendimento', count: '1.903' },
            { key: 'park', label: 'Estacionar', count: '8.705' },
          ]}
          play={
            <>
              <strong>Jogada:</strong> Ligação do fundador em até 48 h. Importação dos anúncios
              feita por nós.
            </>
          }
        />
        <div id="story-panel" role="tabpanel" className="rounded-card border border-line bg-white">
          <table className="w-full type-body-s">
            <thead className="bg-subtle text-left type-caption font-semibold">
              <tr>
                <th className="px-3 py-2">Corretor</th>
                <th className="px-3 py-2">P · E</th>
                <th className="px-3 py-2 text-right">Prioridade</th>
                <th className="px-3 py-2">Último contato</th>
                <th className="px-3 py-2">Canal disponível</th>
                <th className="px-3 py-2">Próximo passo</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => (
                <tr key={r.name} className="border-t border-line">
                  <td className="px-3 py-3">
                    <p className="font-semibold">{r.name}</p>
                    <span className="rounded-control border border-ink-700 px-1.5 type-code whitespace-nowrap">
                      {r.creci}
                    </span>
                  </td>
                  <td className="px-3 py-3">
                    <ScorePair p={r.p} e={r.e} coverage={r.cov} labels={LABELS} />
                  </td>
                  <td className="px-3 py-3 text-right font-mono">{r.prio}</td>
                  <td className="px-3 py-3">{r.last}</td>
                  <td className="px-3 py-3">E-mail · Telefone</td>
                  <td className="px-3 py-3">{r.next}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {readOnly ? null : (
          <div className="flex justify-end gap-2">
            <Button variant="secondary">Atribuir responsável</Button>
            <Button variant="secondary">Mover para Estacionar</Button>
          </div>
        )}
      </div>
    </Frame>
  );
}

export const Fila: Story = { render: () => <Queue /> };
export const FilaPontuacaoDesatualizada: Story = {
  name: 'Fila · pontuação desatualizada',
  render: () => <Queue banner="stale" />,
};
export const FilaModoAlcance: Story = {
  name: 'Fila · modo alcance (H3 rejeitada)',
  render: () => <Queue banner="reach" />,
};
export const FilaLeitura: Story = {
  name: 'Fila · papel Leitura (sem ações)',
  render: () => <Queue readOnly />,
};

export const FilaVazia: Story = {
  name: 'Fila · sem base',
  render: () => (
    <Frame current="prospectingQueue">
      <EmptyState
        title="Nenhuma base importada ainda"
        description="A fila nasce da base do CRECI-SP. Depois de importar, cada registro é enriquecido e recebe P e E durante a noite."
        actions={<Button>Importar base CRECI</Button>}
      />
    </Frame>
  ),
};

export const FilaSemResultado: Story = {
  name: 'Fila · filtros sem resultado',
  render: () => (
    <Frame current="prospectingQueue">
      <EmptyState
        title="Nenhum corretor com esses filtros"
        actions={<Button variant="ghost">Limpar filtros</Button>}
      />
    </Frame>
  ),
};

export const FilaCarregando: Story = {
  name: 'Fila · carregando',
  render: () => (
    <Frame current="prospectingQueue">
      <LoadingState title="Carregando a fila" rows={6} />
    </Frame>
  ),
};

export const Componentes: Story = {
  render: () => (
    <div className="flex flex-col gap-6 p-8">
      <div className="flex flex-wrap gap-6">
        {(Object.keys(QUADRANT_LABEL) as QuadrantKey[]).map((q, i) => (
          <ScorePair
            key={q}
            p={[82, 91, 41, 22][i]!}
            e={[71, 38, 77, 18][i]!}
            coverage={[1, 0.85, 0.65, 0.3][i]}
            labels={LABELS}
            aside={<QuadrantPill quadrant={q} label={QUADRANT_LABEL[q]} />}
          />
        ))}
        <QuadrantPill quadrant={null} label="Sem quadrante" />
      </div>
      <div className="w-80 rounded-card bg-ink-900 p-4 type-body-s text-white">
        <WhyHere
          title="Por que está aqui?"
          lines={[
            '46 anúncios ativos (percentil 92)',
            'Moema e Vila Mariana entre os nossos bairros-foco (percentil 85)',
            'demo marcada',
          ]}
          footer="modelo v1.0 · pontuado 25/11 4h10"
        />
      </div>
      <div className="flex flex-col gap-2">
        <ActorBadge kind="claude_mcp" label="via Claude" person="Filipe" />
        <ActorBadge kind="automation" label="Automação" />
        <ActorBadge kind="model" label="Modelo" />
        <ActorBadge kind="staff" label="Filipe" />
      </div>
    </div>
  ),
};

function Prospect360({
  state,
}: {
  state: 'main' | 'new' | 'review' | 'suppressed' | 'converted' | 'holdout';
}) {
  return (
    <Frame current="prospectingQueue">
      <div className="flex flex-col gap-5">
        <BackofficePageHeader title="Corretor 360" />
        {state === 'review' ? (
          <Callout tone="attention">
            Revisar correspondência. Imovelweb (manual) (Anúncios ativos: 6) bate com 0,66 de
            confiança. Confirme antes de usar no P.
          </Callout>
        ) : null}
        {state === 'suppressed' ? (
          <Callout tone="risk">
            Pediu para não receber mensagens em 12/11/2026. Envios desativados para sempre. Motivo:
            respondeu SAIR à mensagem de 12/11.
          </Callout>
        ) : null}
        {state === 'converted' ? (
          <Callout tone="info">
            Cadastrou-se em 24/11/2026. Segue em Verificação CRECI (BO2) e depois em Corretor 360
            (BO13).
          </Callout>
        ) : null}
        {state === 'holdout' ? (
          <Callout tone="info">
            Este registro foi sorteado para o grupo de controle (10%): é contatado independentemente
            da nota, para medir se o modelo funciona.
          </Callout>
        ) : null}
        <Panel>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="type-display-l">Marina Okada</h2>
            <span className="rounded-control border border-ink-700 px-1.5 type-code">
              CRECI-SP 214.583-F
            </span>
            <QuadrantPill
              quadrant={state === 'new' ? 'win_attention' : 'close_now'}
              label={state === 'new' ? 'Conquistar atenção' : 'Fechar agora'}
            />
            <span className="rounded-pill bg-ink-100 px-2 py-0.5 type-caption font-semibold text-ink-700">
              {state === 'suppressed'
                ? 'Suprimido'
                : state === 'converted'
                  ? 'Cadastrado'
                  : state === 'new'
                    ? 'Novo'
                    : 'Demo marcada'}
            </span>
          </div>
          <p className="mt-2 type-caption text-fg-muted">
            WhatsApp: sem opt-in · E-mail: legítimo interesse
          </p>
        </Panel>
        <Panel title="Pontuação">
          <div className="flex flex-col gap-4">
            <ScorePair
              p={state === 'new' ? 74 : 82}
              e={state === 'new' ? 58 : 61}
              coverage={1}
              size="md"
              labels={LABELS}
            />
            <ScoreBreakdownTable
              caption="Potencial (P)"
              headers={{
                component: 'Componente',
                weight: 'Peso',
                measured: 'Medido',
                percentile: 'Percentil',
                points: 'Pontos',
              }}
              rows={[
                ['Volume de estoque', '30', '46 anúncios', '92', '27,6'],
                ['Encaixe com nossos bairros', '20', 'Moema, Vila Mariana', '85', '17,0'],
                ['Faixa de preço', '15', 'mediana R$ 1.200.000', '78', '11,7'],
                ['Escala PF/PJ', '15', 'PF ligado a imobiliária', '60', '9,0'],
                ['Novos em 30 dias', '10', '9 anúncios', '88', '8,8'],
                ['Exclusividade', '10', '31% só dele(a)', '79', '7,9'],
              ].map(([component, weight, measured, percentile, points]) => ({
                key: component!,
                component,
                weight: weight!,
                measured,
                percentile: percentile!,
                points: points!,
              }))}
              totalLabel="Potencial"
              total="82"
            />
            <p className="rounded-control bg-subtle px-3 py-2 font-mono type-caption">
              {state === 'new'
                ? 'E = E0 (58). Ainda sem contato, sem E1.'
                : 'E = 33% E0 + 67% E1 (2 contatos) = 61'}
            </p>
          </div>
        </Panel>
        <Panel title="Enriquecimento">
          <EnrichmentSourceTable
            caption="Dados por fonte"
            headers={{
              source: 'Fonte',
              field: 'Dado',
              value: 'Valor',
              confidence: 'Confiança',
              collectedAt: 'Coletado em',
            }}
            rows={[
              {
                key: '1',
                source: 'Consulta CRECI-SP (manual)',
                field: 'Situação no CRECI',
                value: 'Ativo',
                confidence: '1,00',
                low: false,
                collectedAt: '15/11',
              },
              {
                key: '2',
                source: 'Receita (CNPJ)',
                field: 'Empresa',
                value: 'Não encontrado',
                confidence: '—',
                low: false,
                collectedAt: '15/11',
              },
              {
                key: '3',
                source: 'ZAP (contagem manual)',
                field: 'Anúncios ativos',
                value: '31',
                confidence: '1,00',
                low: false,
                collectedAt: '18/11',
              },
              {
                key: '4',
                source: 'Imovelweb (manual)',
                field: 'Anúncios ativos',
                value: '6',
                confidence: '0,66',
                low: state === 'review' || state === 'main',
                collectedAt: '18/11',
                actions: (
                  <span className="flex gap-2">
                    <Button size="sm" variant="secondary">
                      Confirmar
                    </Button>
                    <Button size="sm" variant="secondary">
                      Não é esta pessoa
                    </Button>
                  </span>
                ),
              },
              {
                key: '5',
                source: 'Google',
                field: 'Perfil da empresa',
                value: 'Perfil no Google encontrado',
                confidence: '0,88',
                low: false,
                collectedAt: '16/11',
              },
            ]}
          />
        </Panel>
      </div>
    </Frame>
  );
}

export const Corretor360: Story = {
  render: () => <Prospect360 state="main" />,
};
export const Corretor360Novo: Story = {
  name: '360 · novo, só E0',
  render: () => <Prospect360 state="new" />,
};
export const Corretor360Revisao: Story = {
  name: '360 · baixa confiança',
  render: () => <Prospect360 state="review" />,
};
export const Corretor360Suprimido: Story = {
  name: '360 · suprimido após SAIR',
  render: () => <Prospect360 state="suppressed" />,
};
export const Corretor360Convertido: Story = {
  name: '360 · convertido',
  render: () => <Prospect360 state="converted" />,
};
export const Corretor360Controle: Story = {
  name: '360 · grupo de controle',
  render: () => <Prospect360 state="holdout" />,
};
