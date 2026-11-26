import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import {
  ActorBadge,
  NeedsYouStrip,
  QuadrantPill,
  QuadrantTabs,
  ScorePair,
} from './Prospecting.tsx';

const LABELS = {
  p: 'Potencial',
  e: 'Engajamento',
  coverage: (pct: string) => `dados ${pct}`,
  insufficient: 'dados insuficientes',
};

describe('QuadrantPill', () => {
  it('uses attention for "Fechar agora", ink for the rest, dashed for "Estacionar"', () => {
    render(
      <>
        <QuadrantPill quadrant="close_now" label="Fechar agora" />
        <QuadrantPill quadrant="self_serve" label="Autoatendimento" />
        <QuadrantPill quadrant="park" label="Estacionar" />
      </>,
    );
    expect(screen.getByText('Fechar agora').className).toContain('bg-yellow-50');
    const selfServe = screen.getByText('Autoatendimento').className;
    expect(selfServe).toContain('bg-ink-100');
    expect(selfServe).not.toMatch(/green|blue/);
    expect(screen.getByText('Estacionar').className).toContain('border-dashed');
  });
});

describe('ScorePair', () => {
  it('shows P, E and the data coverage', () => {
    render(<ScorePair p={82.4} e={61} coverage={0.65} labels={LABELS} />);
    expect(screen.getByText('82')).toBeInTheDocument();
    expect(screen.getByText('61')).toBeInTheDocument();
    expect(screen.getByText('dados 65%')).toBeInTheDocument();
    expect(screen.getByTitle('Potencial')).toHaveTextContent('P');
  });

  it('flags insufficient data below half of the weight', () => {
    render(<ScorePair p={50} e={40} coverage={0.3} labels={LABELS} />);
    expect(screen.getByText('dados insuficientes')).toBeInTheDocument();
  });
});

describe('QuadrantTabs', () => {
  function Harness() {
    const [current, setCurrent] = useState('close_now');
    return (
      <QuadrantTabs
        label="Quadrantes"
        panelId="p"
        current={current}
        onChange={setCurrent}
        tabs={[
          { key: 'close_now', label: 'Fechar agora', count: '142' },
          { key: 'win_attention', label: 'Conquistar atenção', count: '486' },
          { key: 'park', label: 'Estacionar', count: '8.705' },
        ]}
      />
    );
  }

  it('moves with the arrow keys and keeps one tab in the tab order', async () => {
    render(<Harness />);
    const first = screen.getByRole('tab', { name: /Fechar agora/ });
    expect(first).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Estacionar/ })).toHaveAttribute('tabindex', '-1');
    first.focus();
    await userEvent.keyboard('{ArrowRight}');
    const second = screen.getByRole('tab', { name: /Conquistar/ });
    expect(second).toHaveAttribute('aria-selected', 'true');
    expect(second).toHaveFocus();
    await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(screen.getByRole('tab', { name: /Estacionar/ })).toHaveFocus();
  });
});

describe('NeedsYouStrip', () => {
  it('lists only what needs a person and runs the action', async () => {
    const open = vi.fn();
    render(
      <NeedsYouStrip
        label="Precisa de você"
        items={[
          {
            key: 'i',
            title: '39 corretores com dados insuficientes',
            action: { label: 'abrir', onClick: open },
          },
        ]}
      />,
    );
    expect(screen.getByRole('list', { name: 'Precisa de você' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'abrir' }));
    expect(open).toHaveBeenCalled();
  });

  it('renders nothing without items', () => {
    const { container } = render(<NeedsYouStrip label="Precisa de você" items={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('ActorBadge', () => {
  it('names Claude and the person behind it', () => {
    render(<ActorBadge kind="claude_mcp" label="via Claude" person="Filipe" />);
    expect(screen.getByText('via Claude')).toBeInTheDocument();
    expect(screen.getByText('Filipe')).toBeInTheDocument();
  });
});
