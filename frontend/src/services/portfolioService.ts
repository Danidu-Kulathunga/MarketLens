import { apiClient } from './apiClient';

export interface PortfolioDto {
  id: string;
  name: string;
  description: string | null;
  currency: string;
  holdingsCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface CreatePortfolioPayload {
  name: string;
  description?: string;
  currency?: string;
}

export interface UpdatePortfolioPayload {
  name: string;
  description?: string;
  currency?: string;
}

export interface DeletePortfolioDto {
  id: string;
  name: string;
  deletedHoldingsCount: number;
  deleted: boolean;
}

export interface HoldingDto {
  id: string;
  portfolioId: string;
  instrumentId: string | null;
  symbol: string;
  companyName: string;
  quantity: number;
  avgPurchasePrice: number;
  purchaseDate: string;
  notes: string | null;
  currentPrice: number;
  marketValue: number;
  totalCost: number;
  gainLoss: number;
  returnPercent: number;
  priceStale: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface PortfolioValuationSummaryDto {
  totalInvestment: number;
  currentValue: number;
  unrealizedGainLoss: number;
  returnPercent: number;
  holdingsCount: number;
  priceStale: boolean;
}

export interface PortfolioHoldingsDto {
  portfolioId: string;
  portfolioName: string;
  currency: string;
  summary: PortfolioValuationSummaryDto;
  holdings: HoldingDto[];
}

export interface CreateHoldingPayload {
  symbol: string;
  quantity: number;
  avgPurchasePrice: number;
  purchaseDate: string;
  notes?: string;
}

export interface UpdateHoldingPayload {
  symbol?: string;
  quantity: number;
  avgPurchasePrice: number;
  purchaseDate: string;
  notes?: string;
}

export interface DeleteHoldingDto {
  id: string;
  portfolioId: string;
  symbol: string;
  deleted: boolean;
}

export interface WatchlistItemDto {
  id: string;
  instrumentId: string | null;
  symbol: string;
  companyName: string;
  notes: string | null;
  currentPrice: number | null;
  change: number | null;
  changePercent: number | null;
  priceStale: boolean;
  addedAt: string;
}

export interface WatchlistDto {
  id: string;
  name: string;
  itemsCount: number;
  items: WatchlistItemDto[];
  createdAt: string;
  updatedAt: string;
}

export interface CreateWatchlistPayload {
  name: string;
}

export interface UpdateWatchlistPayload {
  name: string;
}

export interface AddWatchlistItemPayload {
  symbol: string;
  notes?: string;
}

export interface DeleteWatchlistDto {
  id: string;
  name: string;
  deletedItemsCount: number;
  deleted: boolean;
}

export interface DeleteWatchlistItemDto {
  watchlistId: string;
  symbol: string;
  deleted: boolean;
}

export interface InstrumentSearchResult {
  symbol: string;
  name: string;
  exchange?: string;
  price?: number;
}

interface MarketSearchApiResponse {
  items?: Array<{
    symbol: string;
    name?: string;
    exchange?: string;
    price?: number;
  }>;
}

export const portfolioService = {
  // Portfolios (M2-03)
  listPortfolios(): Promise<PortfolioDto[]> {
    return apiClient.get<PortfolioDto[]>('/portfolios');
  },

  createPortfolio(payload: CreatePortfolioPayload): Promise<PortfolioDto> {
    return apiClient.post<PortfolioDto>('/portfolios', payload);
  },

  updatePortfolio(portfolioId: string, payload: UpdatePortfolioPayload): Promise<PortfolioDto> {
    return apiClient.put<PortfolioDto>(`/portfolios/${portfolioId}`, payload);
  },

  deletePortfolio(portfolioId: string): Promise<DeletePortfolioDto> {
    return apiClient.delete<DeletePortfolioDto>(`/portfolios/${portfolioId}`);
  },

  // Holdings (M2-04)
  getHoldings(portfolioId: string): Promise<PortfolioHoldingsDto> {
    return apiClient.get<PortfolioHoldingsDto>(`/portfolios/${portfolioId}/holdings`);
  },

  addHolding(portfolioId: string, payload: CreateHoldingPayload): Promise<HoldingDto> {
    return apiClient.post<HoldingDto>(`/portfolios/${portfolioId}/holdings`, payload);
  },

  updateHolding(
    portfolioId: string,
    holdingId: string,
    payload: UpdateHoldingPayload
  ): Promise<HoldingDto> {
    return apiClient.put<HoldingDto>(`/portfolios/${portfolioId}/holdings/${holdingId}`, payload);
  },

  deleteHolding(portfolioId: string, holdingId: string): Promise<DeleteHoldingDto> {
    return apiClient.delete<DeleteHoldingDto>(`/portfolios/${portfolioId}/holdings/${holdingId}`);
  },

  // Watchlists (M2-05)
  listWatchlists(): Promise<WatchlistDto[]> {
    return apiClient.get<WatchlistDto[]>('/watchlists');
  },

  createWatchlist(payload: CreateWatchlistPayload): Promise<WatchlistDto> {
    return apiClient.post<WatchlistDto>('/watchlists', payload);
  },

  updateWatchlist(watchlistId: string, payload: UpdateWatchlistPayload): Promise<WatchlistDto> {
    return apiClient.put<WatchlistDto>(`/watchlists/${watchlistId}`, payload);
  },

  deleteWatchlist(watchlistId: string): Promise<DeleteWatchlistDto> {
    return apiClient.delete<DeleteWatchlistDto>(`/watchlists/${watchlistId}`);
  },

  addWatchlistItem(
    watchlistId: string,
    payload: AddWatchlistItemPayload
  ): Promise<WatchlistItemDto> {
    return apiClient.post<WatchlistItemDto>(`/watchlists/${watchlistId}/items`, payload);
  },

  removeWatchlistItem(watchlistId: string, symbol: string): Promise<DeleteWatchlistItemDto> {
    return apiClient.delete<DeleteWatchlistItemDto>(
      `/watchlists/${watchlistId}/items/${encodeURIComponent(symbol)}`
    );
  },

  // Instrument search via M1 (M1-05)
  async searchInstruments(query: string): Promise<InstrumentSearchResult[]> {
    const trimmed = query.trim();
    if (!trimmed) {
      return [];
    }
    try {
      const result = await apiClient.get<MarketSearchApiResponse | InstrumentSearchResult[]>(
        `/market/search?q=${encodeURIComponent(trimmed)}&limit=8`
      );
      if (Array.isArray(result)) {
        return result;
      }
      if (result && Array.isArray(result.items)) {
        return result.items.map((item) => ({
          symbol: item.symbol,
          name: item.name || item.symbol,
          exchange: item.exchange,
          price: item.price,
        }));
      }
      return [];
    } catch {
      return [];
    }
  },
};
