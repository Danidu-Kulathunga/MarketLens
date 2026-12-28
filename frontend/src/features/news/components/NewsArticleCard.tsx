import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Clock, ExternalLink, ArrowUpRight, Bookmark } from 'lucide-react';
import { Badge, Card } from '@/components/ui';
import { CanonicalArticle } from '@/types';
import { formatDate, formatRelativeTime } from '@/utils/formatters';

export interface NewsArticleCardProps {
  article: CanonicalArticle;
  compact?: boolean;
  onSymbolClick?: (symbol: string) => void;
  isBookmarked?: boolean;
  bookmarkBusy?: boolean;
  onToggleBookmark?: (article: CanonicalArticle) => void;
}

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

export const NewsArticleCard: React.FC<NewsArticleCardProps> = ({
  article,
  compact = false,
  onSymbolClick,
  isBookmarked = false,
  bookmarkBusy = false,
  onToggleBookmark,
}) => {
  const navigate = useNavigate();
  const location = useLocation();

  const detailPath = `/news/${encodeURIComponent(article.id)}`;
  const backPath = `${location.pathname}${location.search}`;
  const externalUrl = getSafeExternalUrl(article.url);

  const handleSymbolClick = (symbol: string) => {
    if (onSymbolClick) {
      onSymbolClick(symbol);
      return;
    }
    navigate(`/markets/${encodeURIComponent(symbol)}`);
  };

  return (
    <article>
      <Card
        className={
          compact
            ? 'p-4 hover:border-gray-300 transition-colors space-y-2.5'
            : 'p-5 hover:border-gray-300 transition-colors space-y-3'
        }
      >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="font-bold text-gray-900">{article.source}</span>
          <span className="text-gray-300" aria-hidden="true">
            •
          </span>
          <time
            dateTime={article.publishedAt}
            title={formatDate(article.publishedAt, {
              month: 'short',
              day: 'numeric',
              year: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
              timeZone: 'UTC',
              timeZoneName: 'short',
            })}
            className="inline-flex items-center gap-1 text-gray-500"
          >
            <Clock className="w-3 h-3 text-gray-400" />
            <span>{formatRelativeTime(article.publishedAt)}</span>
            <span className="hidden sm:inline text-gray-400">
              ({formatDate(article.publishedAt)})
            </span>
          </time>
        </div>

        <div className="flex items-center gap-2">
          {article.category && (
            <Badge variant="info" size="sm">
              {article.category}
            </Badge>
          )}
          {onToggleBookmark && (
            <button
              type="button"
              aria-label={isBookmarked ? 'Saved' : 'Save'}
              aria-pressed={isBookmarked}
              title={isBookmarked ? 'Remove from Saved Articles' : 'Save Article'}
              disabled={bookmarkBusy}
              onClick={() => onToggleBookmark(article)}
              className={
                isBookmarked
                  ? 'inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-[#111827] bg-[#111827] text-white text-[11px] font-semibold hover:bg-black transition-colors disabled:opacity-50'
                  : 'inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-[#E5E7EB] bg-white text-gray-600 text-[11px] font-semibold hover:text-gray-900 hover:border-gray-300 hover:bg-gray-50 transition-colors disabled:opacity-50'
              }
            >
              <Bookmark
                className={isBookmarked ? 'w-3.5 h-3.5 fill-current' : 'w-3.5 h-3.5'}
              />
              <span>{isBookmarked ? 'Saved' : 'Save'}</span>
            </button>
          )}
        </div>
      </div>

      <div>
        <h3
          className={
            compact
              ? 'text-sm font-bold text-gray-900 leading-snug'
              : 'text-base font-extrabold text-gray-900 leading-snug'
          }
        >
          <Link
            to={detailPath}
            state={{ from: backPath }}
            className="hover:text-indigo-600 transition-colors focus:outline-none focus:underline"
          >
            {article.title}
          </Link>
        </h3>
        {article.summary && (
          <p
            className={
              compact
                ? 'text-xs text-gray-600 mt-1 leading-relaxed line-clamp-2'
                : 'text-xs text-gray-600 mt-1.5 leading-relaxed line-clamp-3'
            }
          >
            {article.summary}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-gray-100">
        <div className="flex flex-wrap items-center gap-1.5">
          {article.companySymbols.length > 0 ? (
            <>
              <span className="text-[11px] text-gray-400 font-semibold mr-0.5">
                Symbols:
              </span>
              {article.companySymbols.map((sym) => (
                <button
                  key={sym}
                  type="button"
                  onClick={() => handleSymbolClick(sym)}
                  className="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 hover:bg-gray-200 text-xs font-mono font-bold text-gray-800 transition-colors"
                >
                  {sym}
                </button>
              ))}
            </>
          ) : (
            <span className="text-[11px] text-gray-400">Market-wide coverage</span>
          )}
        </div>

        <div className="flex items-center gap-3 text-xs font-semibold">
          <Link
            to={detailPath}
            state={{ from: backPath }}
            className="inline-flex items-center gap-1 text-gray-700 hover:text-gray-950 transition-colors"
          >
            <span>Details</span>
            <ArrowUpRight className="w-3.5 h-3.5" />
          </Link>

          {externalUrl && (
            <a
              href={externalUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-indigo-600 hover:text-indigo-800 transition-colors"
            >
              <span>Original Source</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}
        </div>
      </div>
      </Card>
    </article>
  );
};
