import React, { useCallback, useEffect, useState } from 'react';
import { Newspaper } from 'lucide-react';
import { Badge, EmptyState } from '@/components/ui';
import { useDebounce } from '@/hooks/useDebounce';
import { marketService } from '@/services/marketService';
import { ApiError, newsService } from '@/services/newsService';
import { CompanyOption, PaginatedArticles } from '@/types';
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
            {!loading && !error && data && (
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
      </div>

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
            <NewsArticleCard key={article.id} article={article} />
          ))}

          <NewsPagination
            pagination={data.pagination}
            onPageChange={setPage}
            disabled={loading}
          />
        </div>
      )}
    </div>
  );
};
