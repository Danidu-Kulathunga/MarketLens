import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Clock,
  ExternalLink,
  Newspaper,
  Tag,
} from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { ApiError, newsService } from '@/services/newsService';
import { CanonicalArticle } from '@/types';
import { formatDate, formatRelativeTime } from '@/utils/formatters';
import { NewsErrorState } from './components/NewsErrorState';

function getSafeExternalUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

export const ArticleDetailPage: React.FC = () => {
  const { articleId = '' } = useParams<{ articleId: string }>();
  const navigate = useNavigate();
  const location = useLocation();

  const backTarget =
    (location.state as { from?: string } | null)?.from || '/news';

  const [article, setArticle] = useState<CanonicalArticle | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<{ message: string; code?: string } | null>(
    null
  );
  const [retryToken, setRetryToken] = useState(0);

  useEffect(() => {
    if (!articleId.trim()) {
      setLoading(false);
      setNotFound(true);
      setArticle(null);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setNotFound(false);
    setError(null);

    newsService
      .getArticleById(articleId, controller.signal)
      .then((res) => {
        setArticle(res);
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
          if (err.status === 404 || err.code === 'NOT_FOUND') {
            setNotFound(true);
          } else {
            setError({ message: err.message, code: err.code });
          }
        } else if (err instanceof Error) {
          setError({ message: err.message });
        } else {
          setError({ message: 'Failed to load article details.' });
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
  }, [articleId, retryToken]);

  const handleRetry = useCallback(() => {
    setRetryToken((prev) => prev + 1);
  }, []);

  const externalUrl = article ? getSafeExternalUrl(article.url) : null;

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          icon={<ArrowLeft className="w-4 h-4" />}
          onClick={() => navigate(backTarget)}
        >
          Back to News Feed
        </Button>
      </div>

      {loading ? (
        <Card className="p-6 space-y-4" role="status" aria-label="Loading article">
          <div className="flex items-center gap-3">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-36" />
            <Skeleton className="h-5 w-20 rounded-full" />
          </div>
          <Skeleton className="h-8 w-5/6" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-2/3" />
        </Card>
      ) : notFound ? (
        <EmptyState
          icon={<Newspaper className="w-6 h-6" />}
          title="Article Not Found"
          description="The requested news article could not be found or may have been removed."
          actionLabel="Return to News Feed"
          onAction={() => navigate('/news')}
        />
      ) : error ? (
        <NewsErrorState
          title="Unable to load article"
          message={error.message}
          code={error.code}
          onRetry={handleRetry}
        />
      ) : article ? (
        <article>
          <Card className="p-6 sm:p-8 space-y-6">
            {/* Metadata bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs border-b border-gray-100 pb-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-gray-900">{article.source}</span>
                <span className="text-gray-300" aria-hidden="true">
                  •
                </span>
                <time
                  dateTime={article.publishedAt}
                  className="inline-flex items-center gap-1 text-gray-600"
                >
                  <Clock className="w-3.5 h-3.5 text-gray-400" />
                  <span>
                    {formatDate(article.publishedAt, {
                      month: 'short',
                      day: 'numeric',
                      year: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                      timeZone: 'UTC',
                      timeZoneName: 'short',
                    })}
                  </span>
                  <span className="text-gray-400">
                    ({formatRelativeTime(article.publishedAt)})
                  </span>
                </time>
              </div>

              {article.category && (
                <Badge variant="info" size="md">
                  {article.category}
                </Badge>
              )}
            </div>

            {/* Headline & summary */}
            <div className="space-y-4">
              <h1 className="text-2xl font-black text-gray-900 leading-tight tracking-tight">
                {article.title}
              </h1>

              {article.summary ? (
                <p className="text-sm text-gray-700 leading-relaxed whitespace-pre-line">
                  {article.summary}
                </p>
              ) : (
                <p className="text-sm text-gray-500 italic">
                  No summary excerpt is stored for this article. Read the full
                  story at the original publisher below.
                </p>
              )}
            </div>

            {/* Linked CSE companies */}
            <div className="pt-4 border-t border-gray-100 space-y-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">
                <Tag className="w-3.5 h-3.5" />
                <span>Related CSE Companies</span>
              </div>

              {article.companySymbols.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {article.companySymbols.map((sym) => (
                    <div
                      key={sym}
                      className="inline-flex items-center rounded-lg border border-gray-200 bg-gray-50 overflow-hidden text-xs"
                    >
                      <Link
                        to={`/markets/${encodeURIComponent(sym)}`}
                        className="px-2.5 py-1.5 font-mono font-bold text-gray-900 hover:bg-gray-200 transition-colors"
                      >
                        {sym}
                      </Link>
                      <Link
                        to={`/news?symbol=${encodeURIComponent(sym)}`}
                        className="px-2 py-1.5 text-[11px] font-medium text-indigo-600 border-l border-gray-200 hover:bg-indigo-50 transition-colors"
                      >
                        More news
                      </Link>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-500">
                  This article covers broader market or macroeconomic news with no
                  specific CSE company linked.
                </p>
              )}
            </div>

            {/* External publisher CTA */}
            {externalUrl && (
              <div className="pt-4 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-gray-500">
                  Published by <strong className="text-gray-700">{article.source}</strong>
                </span>
                <a
                  href={externalUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#111827] text-white text-xs font-semibold hover:bg-black transition-colors"
                >
                  <span>Read Full Article on {article.source}</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            )}
          </Card>
        </article>
      ) : null}
    </div>
  );
};
