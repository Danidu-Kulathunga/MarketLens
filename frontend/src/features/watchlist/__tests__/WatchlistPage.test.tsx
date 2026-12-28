import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { WatchlistPage } from '../WatchlistPage';
import { ApiError } from '@/services/apiClient';
import { portfolioService, WatchlistDto } from '@/services/portfolioService';

vi.mock('@/services/portfolioService', () => ({
  portfolioService: {
    listWatchlists: vi.fn(),
    createWatchlist: vi.fn(),
    updateWatchlist: vi.fn(),
    deleteWatchlist: vi.fn(),
    addWatchlistItem: vi.fn(),
    removeWatchlistItem: vi.fn(),
    searchInstruments: vi.fn(),
  },
}));

const SAMPLE_WATCHLIST: WatchlistDto = {
  id: 'w-1',
  name: 'CSE Blue Chips',
  itemsCount: 1,
  createdAt: '2026-11-18T09:00:00Z',
  updatedAt: '2026-11-18T09:00:00Z',
  items: [
    {
      id: 'wi-1',
      instrumentId: null,
      symbol: 'JKH.N0000',
      companyName: 'John Keells Holdings PLC',
      notes: 'Watch breakout',
      currentPrice: 198.5,
      change: 6.0,
      changePercent: 3.12,
      priceStale: false,
      addedAt: '2026-11-18T09:05:00Z',
    },
  ],
};

describe('WatchlistPage (M2-08)', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(portfolioService.searchInstruments).mockResolvedValue([]);
  });

  it('renders empty state and creates a new watchlist', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listWatchlists)
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([SAMPLE_WATCHLIST]);
    vi.mocked(portfolioService.createWatchlist).mockResolvedValue(SAMPLE_WATCHLIST);

    render(
      <MemoryRouter>
        <WatchlistPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('No watchlists yet')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /create watchlist/i }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText(/watchlist name/i), 'CSE Blue Chips');
    await user.click(within(dialog).getByRole('button', { name: /^create watchlist$/i }));

    await waitFor(() => {
      expect(portfolioService.createWatchlist).toHaveBeenCalledWith({ name: 'CSE Blue Chips' });
    });
    expect(await screen.findByText('JKH.N0000')).toBeInTheDocument();
  });

  it('displays live price, non-color-only % change, navigates to Asset Detail, and removes symbols', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listWatchlists).mockResolvedValue([SAMPLE_WATCHLIST]);
    vi.mocked(portfolioService.removeWatchlistItem).mockResolvedValue({
      watchlistId: 'w-1',
      symbol: 'JKH.N0000',
      deleted: true,
    });

    render(
      <MemoryRouter initialEntries={['/watchlist']}>
        <Routes>
          <Route path="/watchlist" element={<WatchlistPage />} />
          <Route path="/markets/:symbol" element={<div>Asset Detail JKH.N0000</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText('JKH.N0000')).toBeInTheDocument();
    expect(screen.getByText('Live M1 prices')).toBeInTheDocument();
    expect(screen.getByText(/↑ \+3\.12%/)).toBeInTheDocument();

    // Remove item triggers service call
    await user.click(screen.getByRole('button', { name: /remove jkh\.n0000 from watchlist/i }));
    await waitFor(() => {
      expect(portfolioService.removeWatchlistItem).toHaveBeenCalledWith('w-1', 'JKH.N0000');
    });

    // Quick navigation to Asset Detail page
    await user.click(screen.getByRole('button', { name: /^jkh\.n0000$/i }));
    expect(await screen.findByText('Asset Detail JKH.N0000')).toBeInTheDocument();
  });

  it('surfaces duplicate-symbol backend error and supports retry on API failure', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listWatchlists)
      .mockRejectedValueOnce(new ApiError(503, 'SERVICE_UNAVAILABLE', 'Watchlist service unavailable'))
      .mockResolvedValue([SAMPLE_WATCHLIST]);
    vi.mocked(portfolioService.addWatchlistItem).mockRejectedValue(
      new ApiError(409, 'DUPLICATE_WATCHLIST_ITEM', "Symbol 'JKH.N0000' is already in this watchlist.")
    );

    render(
      <MemoryRouter>
        <WatchlistPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('Watchlist service unavailable')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry/i }));
    await screen.findByText('JKH.N0000');

    await user.click(screen.getByRole('button', { name: /add instrument/i }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText(/instrument symbol/i), 'JKH.N0000');
    await user.click(within(dialog).getByRole('button', { name: /^add instrument$/i }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      "Symbol 'JKH.N0000' is already in this watchlist."
    );
  });
});
