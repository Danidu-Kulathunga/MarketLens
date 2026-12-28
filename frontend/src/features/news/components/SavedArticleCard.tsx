import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  ArrowUpRight,
  Clock,
  ExternalLink,
  Pencil,
  StickyNote,
  Trash2,
} from 'lucide-react';
import { Badge, Button, Card } from '@/components/ui';
import { BookmarkTag, NewsBookmark, UpdateBookmarkInput } from '@/types';
import { formatDate, formatRelativeTime } from '@/utils/formatters';

export const BOOKMARK_TAGS: readonly BookmarkTag[] = [
  'Research',
  'Watch',
  'Bullish',
  'Bearish',
] as const;

export const BOOKMARK_TAG_VARIANTS: Record<
  BookmarkTag,
  'info' | 'warning' | 'success' | 'error'
> = {
  Research: 'info',
  Watch: 'warning',
  Bullish: 'success',
  Bearish: 'error',
};

export const BOOKMARK_NOTE_MAX_LENGTH = 1000;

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

export interface SavedArticleCardProps {
  bookmark: NewsBookmark;
  busy?: boolean;
  onUpdate: (bookmarkId: number, input: UpdateBookmarkInput) => Promise<void>;
  onRemove: (bookmarkId: number) => Promise<void>;
}

export const SavedArticleCard: React.FC<SavedArticleCardProps> = ({
  bookmark,
  busy = false,
  onUpdate,
  onRemove,
}) => {
  const location = useLocation();
  const [editing, setEditing] = useState(false);
  const [draftTag, setDraftTag] = useState<BookmarkTag>(bookmark.tag);
  const [draftNote, setDraftNote] = useState(bookmark.note);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const { article } = bookmark;
  const detailPath = `/news/${encodeURIComponent(article.id)}`;
  const backPath = `${location.pathname}${location.search}`;
  const externalUrl = getSafeExternalUrl(article.url);

  const handleOpenEdit = () => {
    setDraftTag(bookmark.tag);
    setDraftNote(bookmark.note);
    setLocalError(null);
    setEditing(true);
  };

  const handleCancelEdit = () => {
    setDraftTag(bookmark.tag);
    setDraftNote(bookmark.note);
    setLocalError(null);
    setEditing(false);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = draftNote.trim();
    if (trimmed.length > BOOKMARK_NOTE_MAX_LENGTH) {
      setLocalError(
        `Research note must be at most ${BOOKMARK_NOTE_MAX_LENGTH} characters.`
      );
      return;
    }

    setSaving(true);
    setLocalError(null);
    try {
      await onUpdate(bookmark.id, { tag: draftTag, note: trimmed });
      setEditing(false);
    } catch (err: unknown) {
      setLocalError(
        err instanceof Error ? err.message : 'Failed to update saved note.'
      );
    } finally {
      setSaving(false);
    }
  };

  const handleRemove = async () => {
    setRemoving(true);
    setLocalError(null);
    try {
      await onRemove(bookmark.id);
    } catch (err: unknown) {
      setLocalError(
        err instanceof Error ? err.message : 'Failed to remove bookmark.'
      );
      setRemoving(false);
    }
  };

  const isDisabled = busy || saving || removing;

  return (
    <article>
      <Card className="p-5 hover:border-gray-300 transition-colors space-y-3.5">
        {/* Top Metadata Row */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="font-bold text-gray-900">{article.source}</span>
            <span className="text-gray-300" aria-hidden="true">
              •
            </span>
            <time
              dateTime={article.publishedAt}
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
            <Badge
              variant={BOOKMARK_TAG_VARIANTS[bookmark.tag]}
              size="sm"
              dot
            >
              {bookmark.tag}
            </Badge>
            {article.category && (
              <Badge variant="neutral" size="sm">
                {article.category}
              </Badge>
            )}
          </div>
        </div>

        {/* Headline & Summary */}
        <div>
          <h3 className="text-base font-extrabold text-gray-900 leading-snug">
            <Link
              to={detailPath}
              state={{ from: backPath }}
              className="hover:text-indigo-600 transition-colors focus:outline-none focus:underline"
            >
              {article.title}
            </Link>
          </h3>
          {article.summary && (
            <p className="text-xs text-gray-600 mt-1.5 leading-relaxed line-clamp-2">
              {article.summary}
            </p>
          )}
        </div>

        {/* Research Note Display or Inline Edit Form */}
        {editing ? (
          <form
            onSubmit={handleSave}
            className="rounded-lg border border-gray-200 bg-gray-50/80 p-3.5 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label
                htmlFor={`bookmark-tag-${bookmark.id}`}
                className="text-[11px] font-semibold text-gray-600 uppercase tracking-wide"
              >
                Tag
              </label>
              <select
                id={`bookmark-tag-${bookmark.id}`}
                aria-label="Bookmark tag"
                value={draftTag}
                onChange={(e) => setDraftTag(e.target.value as BookmarkTag)}
                disabled={isDisabled}
                className="bg-white border border-[#E5E7EB] text-xs text-[#111827] rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-black focus:border-black"
              >
                {BOOKMARK_TAGS.map((tag) => (
                  <option key={tag} value={tag}>
                    {tag}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label
                  htmlFor={`bookmark-note-${bookmark.id}`}
                  className="text-[11px] font-semibold text-gray-600 uppercase tracking-wide"
                >
                  Research Note
                </label>
                <span className="text-[11px] text-gray-400">
                  {draftNote.trim().length}/{BOOKMARK_NOTE_MAX_LENGTH}
                </span>
              </div>
              <textarea
                id={`bookmark-note-${bookmark.id}`}
                aria-label="Research note"
                rows={3}
                maxLength={BOOKMARK_NOTE_MAX_LENGTH}
                value={draftNote}
                onChange={(e) => setDraftNote(e.target.value)}
                disabled={isDisabled}
                placeholder="Add your thesis, catalysts, or follow-up notes..."
                className="w-full bg-white border border-[#E5E7EB] text-xs text-[#111827] placeholder-[#9CA3AF] rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-black focus:border-black resize-y"
              />
            </div>

            {localError && (
              <p className="text-xs font-medium text-rose-600">{localError}</p>
            )}

            <div className="flex items-center justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleCancelEdit}
                disabled={isDisabled}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                loading={saving}
                disabled={isDisabled}
              >
                Save
              </Button>
            </div>
          </form>
        ) : (
          <div className="rounded-lg border border-gray-100 bg-gray-50/70 px-3.5 py-2.5 flex items-start gap-2">
            <StickyNote className="w-3.5 h-3.5 text-gray-400 mt-0.5 flex-shrink-0" />
            {bookmark.note ? (
              <p className="text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                {bookmark.note}
              </p>
            ) : (
              <p className="text-xs text-gray-400 italic">
                No research note added yet.
              </p>
            )}
          </div>
        )}

        {!editing && localError && (
          <p className="text-xs font-medium text-rose-600">{localError}</p>
        )}

        {/* Footer Actions & Links */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-gray-100">
          <div className="flex items-center gap-2">
            {!editing && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                icon={<Pencil className="w-3.5 h-3.5" />}
                onClick={handleOpenEdit}
                disabled={isDisabled}
              >
                Edit Note
              </Button>
            )}
            <Button
              type="button"
              variant="danger"
              size="sm"
              icon={<Trash2 className="w-3.5 h-3.5" />}
              onClick={handleRemove}
              loading={removing}
              disabled={isDisabled}
            >
              Remove
            </Button>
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
