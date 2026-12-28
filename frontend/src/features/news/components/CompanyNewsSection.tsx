import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Newspaper, ArrowRight } from 'lucide-react';
import { Card, EmptyState } from '@/components/ui';
import { ApiError, newsService } from '@/services/newsService';
import { PaginatedArticles } from '@/types';
import {
  COMPANY_NEWS_PAGE_SIZE,
  isValidCseSymbol,
} from '../constants/newsOptions';
import { NewsArticleCard } from './NewsArticleCard';
import { NewsCardSkeleton } from './NewsCardSkeleton';
import { NewsErrorState } from './NewsErrorState';
import { NewsPagination } from './NewsPagination';

export interface CompanyNewsSectionProps {
  symbol: string;
  companyName?: string;
}

export const CompanyNewsSection: React.FC<CompanyNewsSectionProps> = ({
  symbol,
  companyName,
}) => {
  const normalizedSymbol = symbol.trim().toUpperCase();
  const isCseSymbol = isValidCseSymbol(normalizedSymbol);

  const [page, setPage] = useState(1);
  const [data, setData] = useState<PaginatedArticles | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ message: string; code?: string } | null>(
    null
  );
  const [retryToken, setRetryToken] = useState(0);

  // Reset pagination when navigating to a different asset symbol
  useEffect(() => {
    setPage(1);
    setData(null);
    setError(null);
  }, [normalizedSymbol]);

  useEffect(() => {
    if (!isCseSymbol) {
      setLoading(false);
      setData(null);
      setError(null);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    newsService
      .getCompanyNews(
        normalizedSymbol,
        {
          page,
          pageSize: COMPANY_NEWS_PAGE_SIZE,
          sortBy: 'publishedAt',
          sortOrder: 'desc',
        },
        controller.signal
      )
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
          setError({ message: 'Failed to load company news.' });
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
  }, [isCseSymbol, normalizedSymbol, page, retryToken]);

  const handleRetry = useCallback(() => {
    setRetryToken((prev) => prev + 1);
  }, []);

  return (
    <Card className="p-5 space-y-4" aria-label={`Company news for ${normalizedSymbol}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-gray-100">
        <div className="flex items-center gap-2">
          <Newspaper className="w-4 h-4 text-gray-700" />
          <div>
            <h2 className="text-sm font-bold text-gray-900">
              Company News{companyName ? ` — ${companyName}` : ''}
            </h2>
            <p className="text-[11px] text-gray-500">
              Latest articles linked to {normalizedSymbol}
            </p>
          </div>
        </div>

        {isCseSymbol && (
          <Link
            to={`/news?symbol=${encodeURIComponent(normalizedSymbol)}`}
            className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
          >
            <span>View all {normalizedSymbol} news</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        )}
      </div>

      {!isCseSymbol ? (
        <EmptyState
          icon={<Newspaper className="w-5 h-5" />}
          title="CSE Company Coverage"
          description={`Live company news is indexed for Colombo Stock Exchange symbols (e.g. COMB.N0000, JKH.N0000). "${normalizedSymbol}" is not a CSE ticker.`}
        />
      ) : loading ? (
        <NewsCardSkeleton count={3} compact />
      ) : error ? (
        <NewsErrorState
          title={`Could not load news for ${normalizedSymbol}`}
          message={error.message}
          code={error.code}
          onRetry={handleRetry}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={<Newspaper className="w-5 h-5" />}
          title={`No recent news for ${normalizedSymbol}`}
          description="There are currently no indexed articles linked to this company."
        />
      ) : (
        <div className="space-y-3">
          {data.items.map((article) => (
            <NewsArticleCard key={article.id} article={article} compact />
          ))}

          <NewsPagination
            pagination={data.pagination}
            onPageChange={setPage}
            disabled={loading}
          />
        </div>
      )}
    </Card>
  );
};
