import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Bookmark,
  Check,
  Clock,
  ExternalLink,
  Newspaper,
  StickyNote,
  Tag,
  Trash2,
} from 'lucide-react';
import { Badge, Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { ApiError, newsService } from '@/services/newsService';
import { BookmarkTag, CanonicalArticle, NewsBookmark } from '@/types';
import { formatDate, formatRelativeTime } from '@/utils/formatters';
import { NewsErrorState } from './components/NewsErrorState';
import {
  BOOKMARK_NOTE_MAX_LENGTH,
  BOOKMARK_TAGS,
  BOOKMARK_TAG_VARIANTS,
} from './components/SavedArticleCard';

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

  const [bookmark, setBookmark] = useState<NewsBookmark | null>(null);
  const [bookmarkBusy, setBookmarkBusy] = useState(false);
  const [draftTag, setDraftTag] = useState<BookmarkTag>('Research');
  const [draftNote, setDraftNote] = useState('');
  const [noteSaving, setNoteSaving] = useState(false);
  const [noteSavedFeedback, setNoteSavedFeedback] = useState(false);
  const [bookmarkError, setBookmarkError] = useState<string | null>(null);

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

  // Load current bookmark state for this article without disrupting article display on error
  useEffect(() => {
    if (!article?.id) {
      setBookmark(null);
      return;
    }

    const controller = new AbortController();
    newsService
      .getBookmarks(undefined, controller.signal)
      .then((list) => {
        if (controller.signal.aborted) return;
        const match = list.find((item) => item.articleId === article.id) ?? null;
        setBookmark(match);
        if (match) {
          setDraftTag(match.tag);
          setDraftNote(match.note);
        }
      })
      .catch(() => {
        // Silently ignore background bookmark fetch errors
      });

    return () => {
      controller.abort();
    };
  }, [article?.id]);

  const handleToggleBookmark = useCallback(async () => {
    if (!article || bookmarkBusy) return;
    setBookmarkBusy(true);
    setBookmarkError(null);
    setNoteSavedFeedback(false);
    try {
      if (bookmark) {
        await newsService.deleteBookmark(bookmark.id);
        setBookmark(null);
        setDraftTag('Research');
        setDraftNote('');
      } else {
        const created = await newsService.createBookmark({
          articleId: article.id,
          tag: 'Research',
          note: '',
        });
        setBookmark(created);
        setDraftTag(created.tag);
        setDraftNote(created.note);
      }
    } catch (err: unknown) {
      setBookmarkError(
        err instanceof Error ? err.message : 'Unable to update bookmark.'
      );
    } finally {
      setBookmarkBusy(false);
    }
  }, [article, bookmark, bookmarkBusy]);

  const handleSaveNote = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (!bookmark || noteSaving) return;

      const trimmed = draftNote.trim();
      if (trimmed.length > BOOKMARK_NOTE_MAX_LENGTH) {
        setBookmarkError(
          `Research note must be at most ${BOOKMARK_NOTE_MAX_LENGTH} characters.`
        );
        return;
      }

      setNoteSaving(true);
      setBookmarkError(null);
      setNoteSavedFeedback(false);
      try {
        const updated = await newsService.updateBookmark(bookmark.id, {
          tag: draftTag,
          note: trimmed,
        });
        setBookmark(updated);
        setDraftTag(updated.tag);
        setDraftNote(updated.note);
        setNoteSavedFeedback(true);
      } catch (err: unknown) {
        setBookmarkError(
          err instanceof Error ? err.message : 'Failed to save research note.'
        );
      } finally {
        setNoteSaving(false);
      }
    },
    [bookmark, draftNote, draftTag, noteSaving]
  );

  const handleRemoveBookmark = useCallback(async () => {
    if (!bookmark || bookmarkBusy) return;
    setBookmarkBusy(true);
    setBookmarkError(null);
    setNoteSavedFeedback(false);
    try {
      await newsService.deleteBookmark(bookmark.id);
      setBookmark(null);
      setDraftTag('Research');
      setDraftNote('');
    } catch (err: unknown) {
      setBookmarkError(
        err instanceof Error ? err.message : 'Failed to remove bookmark.'
      );
    } finally {
      setBookmarkBusy(false);
    }
  }, [bookmark, bookmarkBusy]);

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

              <div className="flex items-center gap-2">
                {article.category && (
                  <Badge variant="info" size="md">
                    {article.category}
                  </Badge>
                )}
                <button
                  type="button"
                  aria-label={bookmark ? 'Saved' : 'Save'}
                  aria-pressed={Boolean(bookmark)}
                  disabled={bookmarkBusy}
                  onClick={handleToggleBookmark}
                  className={
                    bookmark
                      ? 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#111827] bg-[#111827] text-white text-xs font-semibold hover:bg-black transition-colors disabled:opacity-50'
                      : 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#E5E7EB] bg-white text-gray-700 text-xs font-semibold hover:text-gray-900 hover:bg-gray-50 transition-colors disabled:opacity-50'
                  }
                >
                  <Bookmark
                    className={bookmark ? 'w-3.5 h-3.5 fill-current' : 'w-3.5 h-3.5'}
                  />
                  <span>{bookmark ? 'Saved' : 'Save'}</span>
                </button>
              </div>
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

            {/* Inline Research Note & Tag panel when bookmarked */}
            {bookmark && (
              <div className="pt-4 border-t border-gray-100">
                <form
                  onSubmit={handleSaveNote}
                  className="rounded-xl border border-gray-200 bg-gray-50/80 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <StickyNote className="w-4 h-4 text-gray-600" />
                      <h2 className="text-xs font-bold text-gray-900 uppercase tracking-wide">
                        Research Note & Tag
                      </h2>
                      <Badge
                        variant={BOOKMARK_TAG_VARIANTS[bookmark.tag]}
                        size="sm"
                        dot
                      >
                        {bookmark.tag}
                      </Badge>
                    </div>

                    <div className="flex items-center gap-2">
                      <label
                        htmlFor="detail-bookmark-tag"
                        className="text-[11px] font-semibold text-gray-500"
                      >
                        Tag
                      </label>
                      <select
                        id="detail-bookmark-tag"
                        aria-label="Bookmark tag"
                        value={draftTag}
                        onChange={(e) => {
                          setDraftTag(e.target.value as BookmarkTag);
                          setNoteSavedFeedback(false);
                        }}
                        disabled={noteSaving || bookmarkBusy}
                        className="bg-white border border-[#E5E7EB] text-xs text-[#111827] rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-black focus:border-black"
                      >
                        {BOOKMARK_TAGS.map((tagOption) => (
                          <option key={tagOption} value={tagOption}>
                            {tagOption}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label
                        htmlFor="detail-bookmark-note"
                        className="text-[11px] font-semibold text-gray-600"
                      >
                        Analyst Note
                      </label>
                      <span className="text-[11px] text-gray-400">
                        {draftNote.trim().length}/{BOOKMARK_NOTE_MAX_LENGTH}
                      </span>
                    </div>
                    <textarea
                      id="detail-bookmark-note"
                      aria-label="Research note"
                      rows={3}
                      maxLength={BOOKMARK_NOTE_MAX_LENGTH}
                      value={draftNote}
                      onChange={(e) => {
                        setDraftNote(e.target.value);
                        setNoteSavedFeedback(false);
                      }}
                      disabled={noteSaving || bookmarkBusy}
                      placeholder="Capture key earnings drivers, valuation implications, or follow-up checks..."
                      className="w-full bg-white border border-[#E5E7EB] text-xs text-[#111827] placeholder-[#9CA3AF] rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-black focus:border-black resize-y"
                    />
                  </div>

                  {bookmarkError && (
                    <p className="text-xs font-medium text-rose-600">
                      {bookmarkError}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Button
                      type="button"
                      variant="danger"
                      size="sm"
                      icon={<Trash2 className="w-3.5 h-3.5" />}
                      onClick={handleRemoveBookmark}
                      loading={bookmarkBusy}
                      disabled={noteSaving}
                    >
                      Remove Bookmark
                    </Button>

                    <div className="flex items-center gap-2">
                      {noteSavedFeedback && (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                          <Check className="w-3.5 h-3.5" />
                          <span>Saved</span>
                        </span>
                      )}
                      <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        loading={noteSaving}
                        disabled={bookmarkBusy}
                      >
                        Save Note
                      </Button>
                    </div>
                  </div>
                </form>
              </div>
            )}

            {!bookmark && bookmarkError && (
              <p className="text-xs font-medium text-rose-600">{bookmarkError}</p>
            )}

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
