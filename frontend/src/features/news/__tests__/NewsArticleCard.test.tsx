import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { NewsArticleCard } from '@/features/news/components/NewsArticleCard';
import { CanonicalArticle } from '@/types';

const SAMPLE_ARTICLE: CanonicalArticle = {
  id: 'c47db4cf-674a-4d34-a8b5-740e5ab10d52',
  title: 'Commercial Bank net profit rises 25 pct in Q3',
  source: 'EconomyNext',
  publishedAt: '2026-12-20T09:30:00Z',
  url: 'https://economynext.com/commercial-bank-q3-profit',
  summary: 'Strong net interest income lifted banking earnings.',
  companySymbols: ['COMB.N0000', 'HNB.N0000'],
  category: 'Banking',
};

describe('NewsArticleCard', () => {
  it('renders canonical article fields, detail link, symbol pills, and safe external link', async () => {
    const user = userEvent.setup();
    const onSymbolClick = vi.fn();

    render(
      <MemoryRouter initialEntries={['/news?category=Banking']}>
        <NewsArticleCard
          article={SAMPLE_ARTICLE}
          onSymbolClick={onSymbolClick}
        />
      </MemoryRouter>
    );

    expect(screen.getByText('EconomyNext')).toBeInTheDocument();
    expect(screen.getByText('Banking')).toBeInTheDocument();
    expect(
      screen.getByText('Strong net interest income lifted banking earnings.')
    ).toBeInTheDocument();

    const headlineLink = screen.getByRole('link', {
      name: SAMPLE_ARTICLE.title,
    });
    expect(headlineLink).toHaveAttribute(
      'href',
      `/news/${SAMPLE_ARTICLE.id}`
    );

    const externalLink = screen.getByRole('link', { name: /Original Source/i });
    expect(externalLink).toHaveAttribute('href', SAMPLE_ARTICLE.url);
    expect(externalLink).toHaveAttribute('target', '_blank');
    expect(externalLink).toHaveAttribute('rel', 'noopener noreferrer');

    await user.click(screen.getByRole('button', { name: 'COMB.N0000' }));
    expect(onSymbolClick).toHaveBeenCalledWith('COMB.N0000');
  });

  it('omits external link for unsafe URL protocols', () => {
    const unsafeArticle: CanonicalArticle = {
      ...SAMPLE_ARTICLE,
      url: 'javascript:alert(1)',
      companySymbols: [],
    };

    render(
      <MemoryRouter>
        <NewsArticleCard article={unsafeArticle} />
      </MemoryRouter>
    );

    expect(
      screen.queryByRole('link', { name: /Original Source/i })
    ).not.toBeInTheDocument();
    expect(screen.getByText('Market-wide coverage')).toBeInTheDocument();
  });
});
