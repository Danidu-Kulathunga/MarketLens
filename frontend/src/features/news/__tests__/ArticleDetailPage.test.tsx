import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ArticleDetailPage } from '@/features/news/ArticleDetailPage';
import { ApiError, newsService } from '@/services/newsService';
import { CanonicalArticle } from '@/types';

const ARTICLE: CanonicalArticle = {
  id: 'c47db4cf-674a-4d34-a8b5-740e5ab10d52',
  title: 'Commercial Bank announces quarterly financial results',
  source: 'EconomyNext',
  publishedAt: '2026-12-20T09:30:00Z',
  url: 'https://economynext.com/commercial-bank-results',
  summary: 'Commercial Bank published strong quarterly results.',
  companySymbols: ['COMB.N0000'],
  category: 'Banking',
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/news/:articleId" element={<ArticleDetailPage />} />
        <Route path="/news" element={<div>News Feed Route</div>} />
      </Routes>
    </MemoryRouter>
  );
}

describe('ArticleDetailPage', () => {
  it('fetches and displays canonical article metadata, company links, and external CTA', async () => {
    const spy = vi
      .spyOn(newsService, 'getArticleById')
      .mockResolvedValueOnce(ARTICLE);

    renderAt(`/news/${ARTICLE.id}`);

    expect(await screen.findByText(ARTICLE.title)).toBeInTheDocument();
    expect(screen.getByText(ARTICLE.summary!)).toBeInTheDocument();
    expect(screen.getByText('Banking')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'COMB.N0000' })).toHaveAttribute(
      'href',
      '/markets/COMB.N0000'
    );
    expect(
      screen.getByRole('link', { name: /Read Full Article on EconomyNext/i })
    ).toHaveAttribute('href', ARTICLE.url);
    expect(spy).toHaveBeenCalledWith(ARTICLE.id, expect.any(AbortSignal));
  });

  it('shows Article Not Found state on 404', async () => {
    vi.spyOn(newsService, 'getArticleById').mockRejectedValueOnce(
      new ApiError(404, 'NOT_FOUND', 'The requested article was not found.')
    );

    renderAt(`/news/${ARTICLE.id}`);

    expect(await screen.findByText('Article Not Found')).toBeInTheDocument();
  });

  it('shows error state and recovers on Retry', async () => {
    const user = userEvent.setup();
    vi.spyOn(newsService, 'getArticleById')
      .mockRejectedValueOnce(
        new ApiError(500, 'INTERNAL_SERVER_ERROR', 'Unexpected error')
      )
      .mockResolvedValueOnce(ARTICLE);

    renderAt(`/news/${ARTICLE.id}`);

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Retry/i }));
    expect(await screen.findByText(ARTICLE.title)).toBeInTheDocument();
  });
});
