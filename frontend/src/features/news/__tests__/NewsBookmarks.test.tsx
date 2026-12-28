import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { NewsPage } from '@/features/news/NewsPage';
import { ArticleDetailPage } from '@/features/news/ArticleDetailPage';
import { newsService } from '@/services/newsService';
import { marketService } from '@/services/marketService';
import { CanonicalArticle, NewsBookmark, PaginatedArticles } from '@/types';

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

function makePage(items: CanonicalArticle[]): PaginatedArticles {
  return {
    items,
    pagination: {
      page: 1,
      pageSize: 12,
      totalItems: items.length,
      totalPages: items.length > 0 ? 1 : 0,
    },
  };
}

function makeBookmark(overrides: Partial<NewsBookmark> = {}): NewsBookmark {
  return {
    id: 101,
    articleId: ARTICLE_1.id,
    tag: 'Research',
    note: '',
    createdAt: '2026-12-27T08:00:00Z',
    updatedAt: '2026-12-27T08:00:00Z',
    article: ARTICLE_1,
    ...overrides,
  };
}

describe('News Bookmarks CRUD UI (Saved Articles & Research Notes)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(marketService, 'getAllStocks').mockResolvedValue([]);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('bookmarks an article from the feed (POST) and displays it in the Saved tab (GET)', async () => {
    const user = userEvent.setup();

    vi.spyOn(newsService, 'getLatestNews').mockResolvedValue(
      makePage([ARTICLE_1, ARTICLE_2])
    );
    const getBookmarksSpy = vi
      .spyOn(newsService, 'getBookmarks')
      .mockResolvedValue([]);

    const createdBookmark = makeBookmark({
      id: 101,
      articleId: ARTICLE_1.id,
      tag: 'Research',
      note: '',
    });
    const createSpy = vi
      .spyOn(newsService, 'createBookmark')
      .mockResolvedValue(createdBookmark);

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
      </MemoryRouter>
    );

    expect(await screen.findByText(ARTICLE_1.title)).toBeInTheDocument();
    expect(getBookmarksSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('tab', { name: 'Saved (0)' })).toBeInTheDocument();

    // Bookmark first article from feed (POST)
    const saveButtons = screen.getAllByRole('button', { name: 'Save' });
    await user.click(saveButtons[0]);

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith({
        articleId: ARTICLE_1.id,
        tag: 'Research',
        note: '',
      });
    });

    expect(
      await screen.findByRole('tab', { name: 'Saved (1)' })
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Saved' })).toBeInTheDocument();

    // Switch to Saved tab (GET)
    await user.click(screen.getByRole('tab', { name: 'Saved (1)' }));
    expect(await screen.findByText(ARTICLE_1.title)).toBeInTheDocument();
    expect(screen.getByText('No research note added yet.')).toBeInTheDocument();
  });

  it('filters saved articles by tag, edits note/tag inline (PATCH), and removes a bookmark (DELETE)', async () => {
    const user = userEvent.setup();

    vi.spyOn(newsService, 'getLatestNews').mockResolvedValue(
      makePage([ARTICLE_1, ARTICLE_2])
    );
    vi.spyOn(newsService, 'getBookmarks').mockResolvedValue([
      makeBookmark({
        id: 101,
        articleId: ARTICLE_1.id,
        tag: 'Research',
        note: '',
      }),
    ]);

    const updatedBookmark = makeBookmark({
      id: 101,
      articleId: ARTICLE_1.id,
      tag: 'Bullish',
      note: 'Strong NIM growth.',
      updatedAt: '2026-12-27T08:10:00Z',
    });
    const updateSpy = vi
      .spyOn(newsService, 'updateBookmark')
      .mockResolvedValue(updatedBookmark);

    const deleteSpy = vi
      .spyOn(newsService, 'deleteBookmark')
      .mockResolvedValue({ deleted: true, id: 101 });

    render(
      <MemoryRouter initialEntries={['/news']}>
        <NewsPage />
      </MemoryRouter>
    );

    expect(
      await screen.findByRole('tab', { name: 'Saved (1)' })
    ).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Saved (1)' }));
    expect(await screen.findByText(ARTICLE_1.title)).toBeInTheDocument();

    // Edit note & tag inline (PATCH)
    await user.click(screen.getByRole('button', { name: /Edit Note/i }));
    await user.selectOptions(screen.getByLabelText('Bookmark tag'), 'Bullish');
    await user.type(
      screen.getByLabelText('Research note'),
      'Strong NIM growth.'
    );
    await user.click(screen.getByRole('button', { name: /^Save$/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(101, {
        tag: 'Bullish',
        note: 'Strong NIM growth.',
      });
    });

    expect(await screen.findByText('Strong NIM growth.')).toBeInTheDocument();

    // Tag filter pill isolates matching tag
    await user.click(screen.getByRole('button', { name: /Bearish/i }));
    expect(screen.getByText('No Bearish articles')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Show All Saved/i }));
    expect(screen.getByText('Strong NIM growth.')).toBeInTheDocument();

    // Remove bookmark (DELETE)
    await user.click(screen.getByRole('button', { name: /Remove/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith(101);
    });

    expect(
      await screen.findByText('No saved articles yet')
    ).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Saved (0)' })).toBeInTheDocument();
  });

  it('supports bookmarking, inline note editing, and removal on ArticleDetailPage', async () => {
    const user = userEvent.setup();

    vi.spyOn(newsService, 'getArticleById').mockResolvedValue(ARTICLE_1);
    vi.spyOn(newsService, 'getBookmarks').mockResolvedValue([]);
    const createSpy = vi
      .spyOn(newsService, 'createBookmark')
      .mockResolvedValue(makeBookmark({ id: 202, tag: 'Research', note: '' }));
    const updateSpy = vi
      .spyOn(newsService, 'updateBookmark')
      .mockResolvedValue(
        makeBookmark({ id: 202, tag: 'Watch', note: 'Watch dividend record date.' })
      );
    const deleteSpy = vi
      .spyOn(newsService, 'deleteBookmark')
      .mockResolvedValue({ deleted: true, id: 202 });

    render(
      <MemoryRouter initialEntries={[`/news/${ARTICLE_1.id}`]}>
        <Routes>
          <Route path="/news/:articleId" element={<ArticleDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText(ARTICLE_1.title)).toBeInTheDocument();

    // Toggle bookmark on detail page -> reveals inline Research Note & Tag panel
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith({
        articleId: ARTICLE_1.id,
        tag: 'Research',
        note: '',
      });
    });

    expect(await screen.findByText('Research Note & Tag')).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText('Bookmark tag'), 'Watch');
    await user.type(
      screen.getByLabelText('Research note'),
      'Watch dividend record date.'
    );
    await user.click(screen.getByRole('button', { name: /Save Note/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(202, {
        tag: 'Watch',
        note: 'Watch dividend record date.',
      });
    });

    await user.click(screen.getByRole('button', { name: /Remove Bookmark/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith(202);
    });
    expect(screen.queryByText('Research Note & Tag')).not.toBeInTheDocument();
  });

  it('sends correct HTTP methods and paths from newsService bookmark methods', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const mockJson = (body: unknown, status = 200) =>
      ({
        ok: status >= 200 && status < 300,
        status,
        json: vi.fn().mockResolvedValue(body),
      }) as unknown as Response;

    const sample = makeBookmark({ id: 77, tag: 'Bullish', note: 'Thesis' });

    fetchMock
      .mockResolvedValueOnce(mockJson({ success: true, data: [sample], error: null }))
      .mockResolvedValueOnce(mockJson({ success: true, data: sample, error: null }, 201))
      .mockResolvedValueOnce(mockJson({ success: true, data: sample, error: null }))
      .mockResolvedValueOnce(
        mockJson({ success: true, data: { deleted: true, id: 77 }, error: null })
      );

    await newsService.getBookmarks('Bullish');
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/news/bookmarks?tag=Bullish');
    expect(fetchMock.mock.calls[0][1].method).toBe('GET');

    await newsService.createBookmark({
      articleId: ARTICLE_1.id,
      tag: 'Bullish',
      note: 'Thesis',
    });
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/news/bookmarks');
    expect(fetchMock.mock.calls[1][1].method).toBe('POST');

    await newsService.updateBookmark(77, { tag: 'Watch', note: 'Updated' });
    expect(fetchMock.mock.calls[2][0]).toBe('/api/v1/news/bookmarks/77');
    expect(fetchMock.mock.calls[2][1].method).toBe('PATCH');

    const delResult = await newsService.deleteBookmark(77);
    expect(fetchMock.mock.calls[3][0]).toBe('/api/v1/news/bookmarks/77');
    expect(fetchMock.mock.calls[3][1].method).toBe('DELETE');
    expect(delResult).toEqual({ deleted: true, id: 77 });
  });
});
