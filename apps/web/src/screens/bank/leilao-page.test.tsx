import { describe, expect, it, vi } from 'vitest';

import type * as BankData from '@/lib/data/bank-listings';

// The page decides between the listing (feature on) and the capture page (feature off).
const getBankCities = vi.fn();
vi.mock('@/lib/data/bank-listings', async (original) => ({
  ...(await original<typeof BankData>()),
  getBankCities: () => getBankCities(),
}));
vi.mock('@/lib/data/market', () => ({
  getCityIndex: vi.fn(async () => null),
  isMarketCity: () => true,
}));
vi.mock('next-intl/server', () => ({ getTranslations: vi.fn(async () => (key: string) => key) }));
vi.mock('@/screens/marketplace/AuctionScreen', () => ({ AuctionScreen: () => null }));

const { default: Page } = await import('@/app/(marketplace)/leilao/page');
const { AuctionScreen } = await import('@/screens/marketplace/AuctionScreen');
const { BankListScreen } = await import('./BankListScreen');

const props = { searchParams: Promise.resolve({}) };

describe('/leilao', () => {
  it('keeps the capture page while the bank listings are off', async () => {
    getBankCities.mockResolvedValueOnce(null);
    const element = await Page(props);
    expect(element.type).toBe(AuctionScreen);
  });

  it('keeps the capture page when the API fails', async () => {
    getBankCities.mockRejectedValueOnce(new Error('down'));
    const element = await Page(props);
    expect(element.type).toBe(AuctionScreen);
  });

  it('shows the listing when the feature is on', async () => {
    getBankCities.mockResolvedValueOnce([
      { state: 'SP', slug: 'sao-paulo', name: 'SAO PAULO', count: 5, estimates_available: true },
    ]);
    const element = await Page(props);
    expect(element.type).toBe(BankListScreen);
    expect(element.props.cityName).toBe('São Paulo');
  });
});
