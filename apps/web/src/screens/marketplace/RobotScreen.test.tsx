import { render, screen } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import { describe, expect, it } from 'vitest';

import messages from '../../../messages/pt-BR.json';

import { RobotScreen } from './RobotScreen';

const wrap = (email: string) =>
  render(
    <NextIntlClientProvider locale="pt-BR" messages={messages}>
      <RobotScreen contactEmail={email} />
    </NextIntlClientProvider>,
  );

describe('RobotScreen', () => {
  it('names the user agent and shows how to block it', () => {
    wrap('');
    expect(
      screen.getByRole('heading', { level: 1, name: 'CasvittaBot, o robô da Casvitta' }),
    ).toBeInTheDocument();
    expect(screen.getByText('CasvittaBot/1.0 (+https://casvitta.com.br/robo)')).toBeInTheDocument();
    expect(screen.getByText(/User-agent: CasvittaBot/)).toBeInTheDocument();
  });

  it('shows the removal e-mail only when one is configured', () => {
    const { unmount } = wrap('');
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    unmount();
    wrap('remocao@exemplo.com.br');
    expect(screen.getByRole('link', { name: 'remocao@exemplo.com.br' })).toHaveAttribute(
      'href',
      'mailto:remocao@exemplo.com.br',
    );
  });
});
