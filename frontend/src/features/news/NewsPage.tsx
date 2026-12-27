import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Bookmark, Newspaper } from 'lucide-react';
import { Badge, EmptyState } from '@/components/ui';
import { useDebounce } from '@/hooks/useDebounce';
import { marketService } from '@/services/marketService';
import { ApiError, newsService } from '@/services/newsService';
import {
  BookmarkTag,
  CanonicalArticle,
  CompanyOption,
  NewsBookmark,
  PaginatedArticles,
  UpdateBookmarkInput,
} from '@/types';
import {
  CURATED_CSE_COMPANIES,
  isValidCseSymbol,
  NEWS_FEED_PAGE_SIZE,
} from './constants/newsOptions';
import {
  toUtcDateEnd,
  toUtcDateStart,
  useNewsQueryState,
} from './hooks/useNewsQueryState';
import { NewsArticleCard } from './components/NewsArticleCard';
import { NewsCardSkeleton } from './components/NewsCardSkeleton';
import { NewsErrorState } from './components/NewsErrorState';
import { NewsFilterBar } from './components/NewsFilterBar';
import { NewsPagination } from './components/NewsPagination';
import {
  BOOKMARK_TAGS,
  SavedArticleCard,
} from './components/SavedArticleCard';

type NewsTab = 'all' | 'saved';
type SavedTagFilter = 'All' | BookmarkTag;

export const NewsPage: React.FC = () => {
  const {
    state,
    dateRangeError,
    hasActiveFilters,
    shouldUseSearchEndpoint,
    updateFilters,
    setKeywordParam,
    setPage,
    resetFilters,
  } = useNewsQueryState();

  const [keywordInput, setKeywordInput] = useState(state.keyword);
  const debouncedKeyword = useDebounce(keywordInput, 350);

  const [companyOptions, setCompanyOptions] = useState<CompanyOption[]>([
    ...CURATED_CSE_COMPANIES,
  ]);
  const [data, setData] = useState<PaginatedArticles | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; code?: string } | null>(
    null
  );
  const [retryToken, setRetryToken] = useState(0);

  // Saved Articles & Research Notes state
  const [activeTab, setActiveTab] = useState<NewsTab>('all');
  const [bookmarks, setBookmarks] = useState<NewsBookmark[]>([]);
  const [bookmarksLoading, setBookmarksLoading] = useState(false);
  const [bookmarksError, setBookmarksError] = useState<{
    message: string;
    code?: string;
  } | null>(null);
  const [bookmarksRetryToken, setBookmarksRetryToken] = useState(0);
  const [savedTagFilter, setSavedTagFilter] = useState<SavedTagFilter>('All');
  const [busyArticleIds, setBusyArticleIds] = useState<Record<string, boolean>>(
    {}
  );
  const [bookmarkActionError, setBookmarkActionError] = useState<string | null>(
    null
  );

  // Sync URL keyword -> local input when changed externally (e.g., reset or browser Back)
  useEffect(() => {
    setKeywordInput(state.keyword);
  }, [state.keyword]);

  // Sync debounced local input -> URL search params with { replace: true }
  useEffect(() => {
    setKeywordParam(debouncedKeyword);
  }, [debouncedKeyword, setKeywordParam]);

  // Load M1 instruments list and merge any valid CSE symbols into the company dropdown
  useEffect(() => {
    let active = true;
    marketService
      .getAllStocks()
      .then((stocks) => {
        if (!active || !Array.isArray(stocks)) return;
        const merged = new Map<string, CompanyOption>();
        for (const entry of CURATED_CSE_COMPANIES) {
          merged.set(entry.symbol, entry);
        }
        for (const stock of stocks) {
          const sym = (stock.symbol || '').trim().toUpperCase();
          if (isValidCseSymbol(sym)) {
            merged.set(sym, { symbol: sym, name: stock.name || sym });
          }
        }
        const sorted = Array.from(merged.values()).sort((a, b) =>
          a.symbol.localeCompare(b.symbol)
        );
        setCompanyOptions(sorted);
      })
      .catch(() => {
        // Keep curated CSE list if marketService fails
      });
    return () => {
      active = false;
    };
  }, []);

  // Fetch canonical articles whenever URL filter/sort/page state changes
  useEffect(() => {
    if (dateRangeError) {
      setLoading(false);
      setError(null);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    const request = shouldUseSearchEndpoint
      ? newsService.searchNews(
          {
            keyword: state.keyword || undefined,
            symbol: state.symbol || undefined,
            source: state.source || undefined,
            category: state.category || undefined,
            from: toUtcDateStart(state.from),
            to: toUtcDateEnd(state.to),
            sortBy: state.sortBy,
            sortOrder: state.sortOrder,
            page: state.page,
            pageSize: NEWS_FEED_PAGE_SIZE,
          },
          controller.signal
        )
      : newsService.getLatestNews(
          {
            source: state.source || undefined,
            category: state.category || undefined,
            page: state.page,
            pageSize: NEWS_FEED_PAGE_SIZE,
          },
          controller.signal
        );

    request
      .then((res) => {
        setData(res);
      })
      .catch((err: unknown) => {
        if (
          typeof err === 'object' &&
          err !== null &&
          'name' in err &&
          (err as { name?: string }).name === 'AbortError'
        ) {
          return;
        }
        if (err instanceof ApiError) {
          setError({ message: err.message, code: err.code });
        } else if (err instanceof Error) {
          setError({ message: err.message });
        } else {
          setError({ message: 'Failed to load financial news.' });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [
    dateRangeError,
    shouldUseSearchEndpoint,
    state.keyword,
    state.symbol,
    state.source,
    state.category,
    state.from,
    state.to,
    state.sortBy,
    state.sortOrder,
    state.page,
    retryToken,
  ]);

  // Load saved articles & research notes for the current user
  useEffect(() => {
    const controller = new AbortController();
    setBookmarksLoading(true);
    setBookmarksError(null);

    newsService
      .getBookmarks(undefined, controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) {
          setBookmarks(items);
        }
      })
      .catch((err: unknown) => {
        if (
          typeof err === 'object' &&
          err !== null &&
          'name' in err &&
          (err as { name?: string }).name === 'AbortError'
        ) {
          return;
        }
        if (err instanceof ApiError) {
          setBookmarksError({ message: err.message, code: err.code });
        } else if (err instanceof Error) {
          setBookmarksError({ message: err.message });
        } else {
          setBookmarksError({ message: 'Failed to load saved articles.' });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setBookmarksLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [bookmarksRetryToken]);

  const bookmarkByArticleId = useMemo(() => {
    const map = new Map<string, NewsBookmark>();
    for (const item of bookmarks) {
      map.set(item.articleId, item);
    }
    return map;
  }, [bookmarks]);

  const filteredBookmarks = useMemo(() => {
    if (savedTagFilter === 'All') return bookmarks;
    return bookmarks.filter((item) => item.tag === savedTagFilter);
  }, [bookmarks, savedTagFilter]);

  const handleToggleBookmark = useCallback(
    async (article: CanonicalArticle) => {
      if (busyArticleIds[article.id]) return;
      setBusyArticleIds((prev) => ({ ...prev, [article.id]: true }));
      setBookmarkActionError(null);

      try {
        const existing = bookmarkByArticleId.get(article.id);
        if (existing) {
          await newsService.deleteBookmark(existing.id);
          setBookmarks((prev) => prev.filter((item) => item.id !== existing.id));
        } else {
          const created = await newsService.createBookmark({
            articleId: article.id,
            tag: 'Research',
            note: '',
          });
          setBookmarks((prev) => [
            created,
            ...prev.filter((item) => item.id !== created.id),
          ]);
        }
      } catch (err: unknown) {
        setBookmarkActionError(
          err instanceof Error
            ? err.message
            : 'Unable to update saved article.'
        );
      } finally {
        setBusyArticleIds((prev) => {
          const next = { ...prev };
          delete next[article.id];
          return next;
        });
      }
    },
    [bookmarkByArticleId, busyArticleIds]
  );

  const handleUpdateBookmark = useCallback(
    async (bookmarkId: number, input: UpdateBookmarkInput) => {
      const updated = await newsService.updateBookmark(bookmarkId, input);
      setBookmarks((prev) => [
        updated,
        ...prev.filter((item) => item.id !== bookmarkId),
      ]);
    },
    []
  );

  const handleRemoveBookmark = useCallback(async (bookmarkId: number) => {
    await newsService.deleteBookmark(bookmarkId);
    setBookmarks((prev) => prev.filter((item) => item.id !== bookmarkId));
  }, []);

  const handleRetryBookmarks = useCallback(() => {
    setBookmarksRetryToken((prev) => prev + 1);
  }, []);

  const handleResetFilters = useCallback(() => {
    setKeywordInput('');
    resetFilters();
  }, [resetFilters]);

  const handleRetry = useCallback(() => {
    setRetryToken((prev) => prev + 1);
  }, []);

  const totalItems = data?.pagination.totalItems ?? 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">
              Financial News & Intelligence
            </h1>
            {activeTab === 'all' && !loading && !error && data && (
              <Badge variant="neutral" size="sm">
                {totalItems.toLocaleString()} articles
              </Badge>
            )}
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Canonical Colombo Stock Exchange & macroeconomic news feed with
            company entity linking and structured filtering
          </p>
        </div>

        {/* 2-Tab Switcher: All News vs Saved (N) */}
        <div
          role="tablist"
          aria-label="News feed views"
          className="inline-flex items-center rounded-xl border border-[#E5E7EB] bg-white p-1 self-start sm:self-auto shadow-sm"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'all'}
            onClick={() => setActiveTab('all')}
            className={
              activeTab === 'all'
                ? 'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#111827] text-white text-xs font-semibold transition-colors'
                : 'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-gray-600 hover:text-gray-900 text-xs font-semibold transition-colors'
            }
          >
            <Newspaper className="w-3.5 h-3.5" />
            <span>All News</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'saved'}
            onClick={() => setActiveTab('saved')}
            className={
              activeTab === 'saved'
                ? 'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#111827] text-white text-xs font-semibold transition-colors'
                : 'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-gray-600 hover:text-gray-900 text-xs font-semibold transition-colors'
            }
          >
            <Bookmark className="w-3.5 h-3.5" />
            <span>Saved ({bookmarks.length})</span>
          </button>
        </div>
      </div>

      {activeTab === 'all' ? (
        <>
          {/* Search, Filters & Sort Controls */}
          <NewsFilterBar
            keywordInput={keywordInput}
            onKeywordInputChange={setKeywordInput}
            state={state}
            companyOptions={companyOptions}
            dateRangeError={dateRangeError}
            hasActiveFilters={hasActiveFilters}
            onUpdateFilters={updateFilters}
            onResetFilters={handleResetFilters}
          />

          {bookmarkActionError && (
            <p className="text-xs font-medium text-rose-600">
              {bookmarkActionError}
            </p>
          )}

          {/* Results Area */}
          {dateRangeError ? (
            <EmptyState
              icon={<Newspaper className="w-5 h-5" />}
              title="Invalid Date Range"
              description={dateRangeError}
              actionLabel="Reset Filters"
              onAction={handleResetFilters}
            />
          ) : loading ? (
            <NewsCardSkeleton count={4} />
          ) : error ? (
            <NewsErrorState
              title="Unable to load news feed"
              message={error.message}
              code={error.code}
              onRetry={handleRetry}
            />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              icon={<Newspaper className="w-5 h-5" />}
              title="No articles found"
              description={
                hasActiveFilters
                  ? 'No indexed articles matched your current search or filter criteria.'
                  : 'No articles are currently available in the feed.'
              }
              actionLabel={hasActiveFilters ? 'Reset Filters' : undefined}
              onAction={hasActiveFilters ? handleResetFilters : undefined}
            />
          ) : (
            <div className="space-y-4">
              {data.items.map((article) => (
                <NewsArticleCard
                  key={article.id}
                  article={article}
                  isBookmarked={bookmarkByArticleId.has(article.id)}
                  bookmarkBusy={Boolean(busyArticleIds[article.id])}
                  onToggleBookmark={handleToggleBookmark}
                />
              ))}

              <NewsPagination
                pagination={data.pagination}
                onPageChange={setPage}
                disabled={loading}
              />
            </div>
          )}
        </>
      ) : (
        <div className="space-y-4">
          {/* Tag Filter Pills */}
          <div
            className="flex flex-wrap items-center gap-2"
            role="group"
            aria-label="Filter saved articles by tag"
          >
            {(['All', ...BOOKMARK_TAGS] as const).map((tagOption) => {
              const isSelected = savedTagFilter === tagOption;
              const count =
                tagOption === 'All'
                  ? bookmarks.length
                  : bookmarks.filter((item) => item.tag === tagOption).length;
              return (
                <button
                  key={tagOption}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setSavedTagFilter(tagOption)}
                  className={
                    isSelected
                      ? 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#111827] text-white text-xs font-semibold transition-colors'
                      : 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white border border-[#E5E7EB] text-gray-600 hover:text-gray-900 hover:bg-gray-50 text-xs font-semibold transition-colors'
                  }
                >
                  <span>{tagOption}</span>
                  <span
                    className={
                      isSelected ? 'text-gray-300' : 'text-gray-400'
                    }
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {bookmarksLoading ? (
            <NewsCardSkeleton count={3} />
          ) : bookmarksError ? (
            <NewsErrorState
              title="Unable to load saved articles"
              message={bookmarksError.message}
              code={bookmarksError.code}
              onRetry={handleRetryBookmarks}
            />
          ) : bookmarks.length === 0 ? (
            <EmptyState
              icon={<Bookmark className="w-5 h-5" />}
              title="No saved articles yet"
              description="Bookmark articles from the news feed to track research notes, bull/bear theses, and follow-up catalysts."
              actionLabel="Browse All News"
              onAction={() => setActiveTab('all')}
            />
          ) : filteredBookmarks.length === 0 ? (
            <EmptyState
              icon={<Bookmark className="w-5 h-5" />}
              title={`No ${savedTagFilter} articles`}
              description="None of your saved articles are tagged with this filter yet."
              actionLabel="Show All Saved"
              onAction={() => setSavedTagFilter('All')}
            />
          ) : (
            <div className="space-y-4">
              {filteredBookmarks.map((bookmark) => (
                <SavedArticleCard
                  key={bookmark.id}
                  bookmark={bookmark}
                  onUpdate={handleUpdateBookmark}
                  onRemove={handleRemoveBookmark}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
