import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { NewsPage } from '@/features/news/NewsPage';
import { ApiError, newsService } from '@/services/newsService';
import { marketService } from '@/services/marketService';
import { CanonicalArticle, PaginatedArticles } from '@/types';

const ARTICLE_1: CanonicalArticle = {
  id: '11111111-1111-4111-8111-111111111111',
  title: 'Commercial Bank announces quarterly earnings growth',
  source: 'EconomyNext',
  publishedAt: '2026-12-20T09:30:00Z',
  url: 'https://economynext.com/comb-earnings',
  summary: 'Net interest income expanded strongly.',
  companySymbols: ['COMB.N0000'],
  category: 'Banking',
};

const ARTICLE_2: CanonicalArticle = {
  id: '22222222-2222-4222-8222-222222222222',
  title: 'CBSL holds overnight policy rate steady',
  source: 'EconomyNext',
  publishedAt: '2026-12-19T11:00:00Z',
  url: 'https://economynext.com/cbsl-rate',
  summary: 'Inflation remains well anchored.',
  companySymbols: [],
  category: 'Sri Lanka Macro',
};

function makePage(
  items: CanonicalArticle[],
  page = 1,
  totalItems = items.length,
  totalPages = Math.max(1, Math.ceil(totalItems / 12))
): PaginatedArticles {
  return {
    items,
    pagination: { page, pageSize: 12, totalItems, totalPages },
  };
}

const LocationDisplay = () => {
  const loc = useLocation();
  return <div data-testid="location-search">{loc.search}</div>;
};

describe('NewsPage (M3-07 & M3-08)', () => {
  beforeEach(() => {
    vi.spyOn(marketService, 'getAllStocks').mockResolvedValue([]);
  });

  it('loads latest news with fixed pageSize=12 and renders no page-size selector', async () => {
    const latestSpy = vi
      .spyOn(newsService, 'getLatestNews')
      .mockResolvedValue(makePage([ARTICLE_1, ARTICLE_2], 1, 24, 2));

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
        <LocationDisplay />
      </MemoryRouter>
    );

    expect(
      await screen.findByText(ARTICLE_1.title)
    ).toBeInTheDocument();
    expect(screen.getByText(ARTICLE_2.title)).toBeInTheDocument();

    expect(latestSpy).toHaveBeenCalledWith(
      { source: undefined, category: undefined, page: 1, pageSize: 12 },
      expect.any(AbortSignal)
    );
    expect(screen.getByTestId('location-search').textContent).toBe('');
    expect(screen.queryByLabelText(/page size/i)).not.toBeInTheDocument();
  });

  it('debounces keyword search, updates URL, and queries /news/search', async () => {
    const user = userEvent.setup();
    vi.spyOn(newsService, 'getLatestNews').mockResolvedValue(
      makePage([ARTICLE_1, ARTICLE_2])
    );
    const searchSpy = vi
      .spyOn(newsService, 'searchNews')
      .mockResolvedValue(makePage([ARTICLE_1]));

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
        <LocationDisplay />
      </MemoryRouter>
    );

    await screen.findByText(ARTICLE_1.title);

    const searchInput = screen.getByLabelText('Search news');
    await user.type(searchInput, 'earnings');

    await waitFor(
      () => {
        expect(searchSpy).toHaveBeenCalledWith(
          expect.objectContaining({
            keyword: 'earnings',
            page: 1,
            pageSize: 12,
          }),
          expect.any(AbortSignal)
        );
      },
      { timeout: 1500 }
    );

    expect(screen.getByTestId('location-search').textContent).toBe(
      '?keyword=earnings'
    );
  });

  it('hydrates filters from URL, converts YYYY-MM-DD dates to UTC ISO bounds, and resets filters cleanly', async () => {
    const user = userEvent.setup();
    const searchSpy = vi
      .spyOn(newsService, 'searchNews')
      .mockResolvedValue(makePage([ARTICLE_1]));
    const latestSpy = vi
      .spyOn(newsService, 'getLatestNews')
      .mockResolvedValue(makePage([ARTICLE_1, ARTICLE_2]));

    render(
      <MemoryRouter
        initialEntries={[
          '/news?symbol=COMB.N0000&source=EconomyNext&category=Banking&from=2026-12-01&to=2026-12-20&sortBy=title&sortOrder=asc',
        ]}
      >
        <NewsPage />
        <LocationDisplay />
      </MemoryRouter>
    );

    await screen.findByText(ARTICLE_1.title);

    expect(searchSpy).toHaveBeenCalledWith(
      {
        keyword: undefined,
        symbol: 'COMB.N0000',
        source: 'EconomyNext',
        category: 'Banking',
        from: '2026-12-01T00:00:00Z',
        to: '2026-12-20T23:59:59Z',
        sortBy: 'title',
        sortOrder: 'asc',
        page: 1,
        pageSize: 12,
      },
      expect.any(AbortSignal)
    );

    // Date inputs reflect YYYY-MM-DD directly
    expect(screen.getByLabelText('From date')).toHaveValue('2026-12-01');
    expect(screen.getByLabelText('To date')).toHaveValue('2026-12-20');

    // Reset Filters restores default /news state
    await user.click(screen.getByRole('button', { name: /Reset Filters/i }));

    await waitFor(() => {
      expect(latestSpy).toHaveBeenCalled();
    });
    expect(screen.getByTestId('location-search').textContent).toBe('');
  });

  it('validates invalid date range without calling backend and supports pagination', async () => {
    const user = userEvent.setup();
    const latestSpy = vi
      .spyOn(newsService, 'getLatestNews')
      .mockResolvedValueOnce(makePage([ARTICLE_1], 1, 24, 2))
      .mockResolvedValueOnce(makePage([ARTICLE_2], 2, 24, 2));
    const searchSpy = vi.spyOn(newsService, 'searchNews');

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
        <LocationDisplay />
      </MemoryRouter>
    );

    await screen.findByText(ARTICLE_1.title);
    await user.click(screen.getByRole('button', { name: /Next/i }));

    await screen.findByText(ARTICLE_2.title);
    expect(latestSpy).toHaveBeenLastCalledWith(
      { source: undefined, category: undefined, page: 2, pageSize: 12 },
      expect.any(AbortSignal)
    );
    expect(screen.getByTestId('location-search').textContent).toBe('?page=2');

    // Enter invalid range (from > to)
    await user.type(screen.getByLabelText('From date'), '2026-12-25');
    await user.type(screen.getByLabelText('To date'), '2026-12-01');

    expect(
      screen.getByText('Invalid Date Range')
    ).toBeInTheDocument();
    // Should not call searchNews with from > to
    const invalidRangeCalls = searchSpy.mock.calls.filter(
      ([params]) =>
        params?.from === '2026-12-25T00:00:00Z' &&
        params?.to === '2026-12-01T23:59:59Z'
    );
    expect(invalidRangeCalls).toHaveLength(0);
  });

  it('shows error state with API error code and recovers on Retry', async () => {
    const user = userEvent.setup();
    const latestSpy = vi
      .spyOn(newsService, 'getLatestNews')
      .mockRejectedValueOnce(
        new ApiError(500, 'INTERNAL_SERVER_ERROR', 'Database temporarily unavailable')
      )
      .mockResolvedValueOnce(makePage([ARTICLE_1]));

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
      </MemoryRouter>
    );

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByText('INTERNAL_SERVER_ERROR')).toBeInTheDocument();
    expect(
      screen.getByText('Database temporarily unavailable')
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Retry/i }));

    expect(await screen.findByText(ARTICLE_1.title)).toBeInTheDocument();
    expect(latestSpy).toHaveBeenCalledTimes(2);
  });
});
