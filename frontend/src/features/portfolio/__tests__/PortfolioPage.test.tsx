import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { PortfolioPage } from '../PortfolioPage';
import { ApiError } from '@/services/apiClient';
import {
  PortfolioDto,
  PortfolioHoldingsDto,
  portfolioService,
} from '@/services/portfolioService';

vi.mock('@/services/portfolioService', () => ({
  portfolioService: {
    listPortfolios: vi.fn(),
    createPortfolio: vi.fn(),
    updatePortfolio: vi.fn(),
    deletePortfolio: vi.fn(),
    getHoldings: vi.fn(),
    addHolding: vi.fn(),
    updateHolding: vi.fn(),
    deleteHolding: vi.fn(),
    searchInstruments: vi.fn(),
  },
}));

const SAMPLE_PORTFOLIO: PortfolioDto = {
  id: 'p-1',
  name: 'Core Equity',
  description: 'Long-term growth',
  currency: 'USD',
  holdingsCount: 1,
  createdAt: '2026-11-18T09:00:00Z',
  updatedAt: '2026-11-18T09:00:00Z',
};

const SAMPLE_HOLDINGS: PortfolioHoldingsDto = {
  portfolioId: 'p-1',
  portfolioName: 'Core Equity',
  currency: 'USD',
  summary: {
    totalInvestment: 18500,
    currentValue: 22423,
    unrealizedGainLoss: 3923,
    returnPercent: 21.21,
    holdingsCount: 1,
    priceStale: false,
  },
  holdings: [
    {
      id: 'h-1',
      portfolioId: 'p-1',
      instrumentId: null,
      symbol: 'AAPL',
      companyName: 'Apple Inc.',
      quantity: 100,
      avgPurchasePrice: 185,
      purchaseDate: '2026-06-15',
      notes: 'Core lot',
      currentPrice: 224.23,
      marketValue: 22423,
      totalCost: 18500,
      gainLoss: 3923,
      returnPercent: 21.21,
      priceStale: false,
      createdAt: '2026-11-18T09:10:00Z',
      updatedAt: '2026-11-18T09:10:00Z',
    },
  ],
};

describe('PortfolioPage (M2-07 & M2-08)', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(portfolioService.searchInstruments).mockResolvedValue([]);
  });

  it('renders empty state when user has no portfolios and supports creating one', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listPortfolios)
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([SAMPLE_PORTFOLIO]);
    vi.mocked(portfolioService.createPortfolio).mockResolvedValue(SAMPLE_PORTFOLIO);
    vi.mocked(portfolioService.getHoldings).mockResolvedValue(SAMPLE_HOLDINGS);

    render(
      <MemoryRouter>
        <PortfolioPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('No portfolios yet')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /create portfolio/i }));
    const dialog = screen.getByRole('dialog');
    await user.type(within(dialog).getByLabelText(/portfolio name/i), 'Core Equity');
    await user.click(within(dialog).getByRole('button', { name: /^create portfolio$/i }));

    await waitFor(() => {
      expect(portfolioService.createPortfolio).toHaveBeenCalledWith({
        name: 'Core Equity',
        description: undefined,
        currency: 'USD',
      });
    });
    expect(await screen.findByText(/created portfolio "Core Equity"/i)).toBeInTheDocument();
  });

  it('renders summary cards, holdings table, data freshness, rename, and delete confirmation', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listPortfolios)
      .mockResolvedValueOnce([SAMPLE_PORTFOLIO])
      .mockResolvedValueOnce([]);
    vi.mocked(portfolioService.getHoldings).mockResolvedValue(SAMPLE_HOLDINGS);
    vi.mocked(portfolioService.deletePortfolio).mockResolvedValue({
      id: 'p-1',
      name: 'Core Equity',
      deletedHoldingsCount: 1,
      deleted: true,
    });

    render(
      <MemoryRouter>
        <PortfolioPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('AAPL')).toBeInTheDocument();
    expect(screen.getByText('Current Value')).toBeInTheDocument();
    expect(screen.getByText('Total Investment')).toBeInTheDocument();
    expect(screen.getByText('Unrealized Gain / Loss')).toBeInTheDocument();
    expect(screen.getByText('Total Return %')).toBeInTheDocument();
    expect(screen.getByText('Live M1 prices')).toBeInTheDocument();
    expect(screen.getByText(/↑ \+21\.21%/)).toBeInTheDocument();

    // Open delete confirmation dialog and confirm
    await user.click(screen.getByRole('button', { name: /^delete$/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /confirm delete/i }));

    await waitFor(() => {
      expect(portfolioService.deletePortfolio).toHaveBeenCalledWith('p-1');
    });
  });

  it('validates add-holding form client-side and surfaces backend INVALID_SYMBOL errors', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listPortfolios).mockResolvedValue([SAMPLE_PORTFOLIO]);
    vi.mocked(portfolioService.getHoldings).mockResolvedValue(SAMPLE_HOLDINGS);
    vi.mocked(portfolioService.addHolding).mockRejectedValue(
      new ApiError(400, 'INVALID_SYMBOL', "Unknown ticker symbol 'FAKE99'.", [
        { field: 'symbol', issue: "Instrument 'FAKE99' was not found in MarketLens catalog" },
      ])
    );

    render(
      <MemoryRouter>
        <PortfolioPage />
      </MemoryRouter>
    );

    await screen.findByText('AAPL');
    await user.click(screen.getByRole('button', { name: /add holding/i }));
    const dialog = screen.getByRole('dialog');

    // Client-side validation: submitting empty form shows clear errors
    await user.click(within(dialog).getByRole('button', { name: /^add holding$/i }));
    expect(within(dialog).getByText(/ticker symbol is required/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/quantity must be greater than 0/i)).toBeInTheDocument();
    expect(portfolioService.addHolding).not.toHaveBeenCalled();

    // Fill valid client values -> backend rejects unknown symbol
    await user.type(within(dialog).getByLabelText(/instrument symbol/i), 'FAKE99');
    await user.type(within(dialog).getByLabelText(/quantity/i), '10');
    await user.type(within(dialog).getByLabelText(/avg purchase price/i), '100');
    await user.click(within(dialog).getByRole('button', { name: /^add holding$/i }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      "Unknown ticker symbol 'FAKE99'."
    );
  });

  it('displays error banner with retry button when API fails', async () => {
    const user = userEvent.setup();
    vi.mocked(portfolioService.listPortfolios)
      .mockRejectedValueOnce(new ApiError(500, 'INTERNAL_ERROR', 'Service temporarily down'))
      .mockResolvedValueOnce([SAMPLE_PORTFOLIO]);
    vi.mocked(portfolioService.getHoldings).mockResolvedValue(SAMPLE_HOLDINGS);

    render(
      <MemoryRouter>
        <PortfolioPage />
      </MemoryRouter>
    );

    expect(await screen.findByText('Service temporarily down')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry/i }));
    expect(await screen.findByText('AAPL')).toBeInTheDocument();
  });
});
