import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { CompanyNewsSection } from '@/features/news/components/CompanyNewsSection';
import { ApiError, newsService } from '@/services/newsService';
import { CanonicalArticle } from '@/types';

const ARTICLE: CanonicalArticle = {
  id: '33333333-3333-4333-8333-333333333333',
  title: 'Commercial Bank expands SME lending facility',
  source: 'EconomyNext',
  publishedAt: '2026-12-20T09:30:00Z',
  url: 'https://economynext.com/comb-sme',
  summary: 'New credit line targets export-oriented SMEs.',
  companySymbols: ['COMB.N0000'],
  category: 'Banking',
};

describe('CompanyNewsSection', () => {
  it('fetches company news with fixed pageSize=5 for a valid CSE symbol', async () => {
    const spy = vi.spyOn(newsService, 'getCompanyNews').mockResolvedValueOnce({
      items: [ARTICLE],
      pagination: { page: 1, pageSize: 5, totalItems: 1, totalPages: 1 },
    });

    render(
      <MemoryRouter>
        <CompanyNewsSection
          symbol="comb.n0000"
          companyName="Commercial Bank of Ceylon PLC"
        />
      </MemoryRouter>
    );

    expect(await screen.findByText(ARTICLE.title)).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith(
      'COMB.N0000',
      {
        page: 1,
        pageSize: 5,
        sortBy: 'publishedAt',
        sortOrder: 'desc',
      },
      expect.any(AbortSignal)
    );
    expect(
      screen.getByRole('link', { name: /View all COMB.N0000 news/i })
    ).toHaveAttribute('href', '/news?symbol=COMB.N0000');
  });

  it('handles non-CSE mock symbols gracefully without firing API requests', () => {
    const spy = vi.spyOn(newsService, 'getCompanyNews');

    render(
      <MemoryRouter>
        <CompanyNewsSection symbol="AAPL" companyName="Apple Inc." />
      </MemoryRouter>
    );

    expect(screen.getByText('CSE Company Coverage')).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();
  });

  it('renders empty state when no articles exist for a CSE symbol', async () => {
    vi.spyOn(newsService, 'getCompanyNews').mockResolvedValueOnce({
      items: [],
      pagination: { page: 1, pageSize: 5, totalItems: 0, totalPages: 0 },
    });

    render(
      <MemoryRouter>
        <CompanyNewsSection symbol="JKH.N0000" />
      </MemoryRouter>
    );

    expect(
      await screen.findByText('No recent news for JKH.N0000')
    ).toBeInTheDocument();
  });

  it('shows error state and recovers on Retry', async () => {
    const user = userEvent.setup();
    vi.spyOn(newsService, 'getCompanyNews')
      .mockRejectedValueOnce(
        new ApiError(502, 'PROVIDER_ERROR', 'Upstream timeout')
      )
      .mockResolvedValueOnce({
        items: [ARTICLE],
        pagination: { page: 1, pageSize: 5, totalItems: 1, totalPages: 1 },
      });

    render(
      <MemoryRouter>
        <CompanyNewsSection symbol="COMB.N0000" />
      </MemoryRouter>
    );

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByText('PROVIDER_ERROR')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Retry/i }));
    expect(await screen.findByText(ARTICLE.title)).toBeInTheDocument();
  });
});
