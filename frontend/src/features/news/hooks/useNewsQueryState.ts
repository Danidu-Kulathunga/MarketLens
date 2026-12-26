import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { NewsSortBy, NewsSortOrder } from '@/types';

export interface NewsQueryState {
  keyword: string;
  symbol: string;
  source: string;
  category: string;
  from: string;
  to: string;
  sortBy: NewsSortBy;
  sortOrder: NewsSortOrder;
  page: number;
}

const DATE_INPUT_REGEX = /^\d{4}-\d{2}-\d{2}$/;

const VALID_SORT_BY: ReadonlySet<string> = new Set(['publishedAt', 'title']);
const VALID_SORT_ORDER: ReadonlySet<string> = new Set(['desc', 'asc']);

function sanitizeDateInput(raw: string | null): string {
  if (!raw) return '';
  const trimmed = raw.trim();
  return DATE_INPUT_REGEX.test(trimmed) ? trimmed : '';
}

function sanitizePage(raw: string | null): number {
  if (!raw) return 1;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1;
}

export function toUtcDateStart(dateYmd: string): string | undefined {
  return DATE_INPUT_REGEX.test(dateYmd) ? `${dateYmd}T00:00:00Z` : undefined;
}

export function toUtcDateEnd(dateYmd: string): string | undefined {
  return DATE_INPUT_REGEX.test(dateYmd) ? `${dateYmd}T23:59:59Z` : undefined;
}

export function useNewsQueryState() {
  const [searchParams, setSearchParams] = useSearchParams();

  const state: NewsQueryState = useMemo(() => {
    const rawSortBy = searchParams.get('sortBy');
    const rawSortOrder = searchParams.get('sortOrder');
    const rawSymbol = searchParams.get('symbol');

    return {
      keyword: searchParams.get('keyword') ?? '',
      symbol: rawSymbol ? rawSymbol.trim().toUpperCase() : '',
      source: searchParams.get('source') ?? '',
      category: searchParams.get('category') ?? '',
      from: sanitizeDateInput(searchParams.get('from')),
      to: sanitizeDateInput(searchParams.get('to')),
      sortBy:
        rawSortBy && VALID_SORT_BY.has(rawSortBy)
          ? (rawSortBy as NewsSortBy)
          : 'publishedAt',
      sortOrder:
        rawSortOrder && VALID_SORT_ORDER.has(rawSortOrder)
          ? (rawSortOrder as NewsSortOrder)
          : 'desc',
      page: sanitizePage(searchParams.get('page')),
    };
  }, [searchParams]);

  const dateRangeError = useMemo(() => {
    if (state.from && state.to && state.from > state.to) {
      return 'Start date must be earlier than or equal to end date.';
    }
    return null;
  }, [state.from, state.to]);

  const hasActiveFilters = useMemo(
    () =>
      Boolean(
        state.keyword.trim() ||
          state.symbol ||
          state.source ||
          state.category ||
          state.from ||
          state.to ||
          state.sortBy !== 'publishedAt' ||
          state.sortOrder !== 'desc'
      ),
    [state]
  );

  const shouldUseSearchEndpoint = useMemo(
    () =>
      Boolean(
        state.keyword.trim() ||
          state.symbol ||
          state.from ||
          state.to ||
          state.sortBy !== 'publishedAt' ||
          state.sortOrder !== 'desc'
      ),
    [state]
  );

  const applyParams = useCallback(
    (next: NewsQueryState, options?: { replace?: boolean }) => {
      const params = new URLSearchParams();
      const kw = next.keyword.trim();
      if (kw) params.set('keyword', kw);
      if (next.symbol.trim()) params.set('symbol', next.symbol.trim().toUpperCase());
      if (next.source.trim()) params.set('source', next.source.trim());
      if (next.category.trim()) params.set('category', next.category.trim());
      if (DATE_INPUT_REGEX.test(next.from)) params.set('from', next.from);
      if (DATE_INPUT_REGEX.test(next.to)) params.set('to', next.to);
      if (next.sortBy !== 'publishedAt') params.set('sortBy', next.sortBy);
      if (next.sortOrder !== 'desc') params.set('sortOrder', next.sortOrder);
      if (next.page > 1) params.set('page', String(next.page));

      setSearchParams(params, { replace: options?.replace ?? false });
    },
    [setSearchParams]
  );

  const updateFilters = useCallback(
    (
      patch: Partial<Omit<NewsQueryState, 'page'>>,
      options?: { replace?: boolean }
    ) => {
      applyParams(
        {
          ...state,
          ...patch,
          page: 1,
        },
        options
      );
    },
    [applyParams, state]
  );

  const setKeywordParam = useCallback(
    (keyword: string) => {
      const trimmed = keyword.trim();
      if (trimmed === state.keyword.trim()) {
        return;
      }
      applyParams(
        {
          ...state,
          keyword: trimmed,
          page: 1,
        },
        { replace: true }
      );
    },
    [applyParams, state]
  );

  const setPage = useCallback(
    (page: number) => {
      const safePage = Math.max(1, Math.floor(page));
      if (safePage === state.page) return;
      applyParams({
        ...state,
        page: safePage,
      });
    },
    [applyParams, state]
  );

  const resetFilters = useCallback(() => {
    setSearchParams(new URLSearchParams(), { replace: false });
  }, [setSearchParams]);

  return {
    state,
    dateRangeError,
    hasActiveFilters,
    shouldUseSearchEndpoint,
    updateFilters,
    setKeywordParam,
    setPage,
    resetFilters,
  };
}
