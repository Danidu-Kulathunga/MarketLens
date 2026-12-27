/**
 * Canonical News API v1 Types
 * Contract: docs/api/NEWS_API_CONTRACT_V1.md
 */

export interface CanonicalArticle {
  id: string;
  title: string;
  source: string;
  publishedAt: string;
  url: string;
  summary: string | null;
  companySymbols: string[];
  category: string | null;
}

export interface NewsPagination {
  page: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
}

export interface PaginatedArticles {
  items: CanonicalArticle[];
  pagination: NewsPagination;
}

export type NewsSortBy = 'publishedAt' | 'title';
export type NewsSortOrder = 'desc' | 'asc';

export interface NewsLatestParams {
  source?: string;
  category?: string;
  page?: number;
  pageSize?: number;
}

export interface NewsSearchParams {
  keyword?: string;
  symbol?: string;
  source?: string;
  category?: string;
  from?: string;
  to?: string;
  sortBy?: NewsSortBy;
  sortOrder?: NewsSortOrder;
  page?: number;
  pageSize?: number;
}

export interface CompanyNewsParams {
  source?: string;
  category?: string;
  from?: string;
  to?: string;
  sortBy?: NewsSortBy;
  sortOrder?: NewsSortOrder;
  page?: number;
  pageSize?: number;
}

export interface CompanyOption {
  symbol: string;
  name: string;
}

export type BookmarkTag = 'Research' | 'Watch' | 'Bullish' | 'Bearish';

export interface NewsBookmark {
  id: number;
  articleId: string;
  tag: BookmarkTag;
  note: string;
  createdAt: string;
  updatedAt: string;
  article: CanonicalArticle;
}

export interface CreateBookmarkInput {
  articleId: string;
  tag?: BookmarkTag;
  note?: string;
}

export interface UpdateBookmarkInput {
  tag?: BookmarkTag;
  note?: string;
}

export interface DeleteBookmarkResult {
  deleted: boolean;
  id: number;
}
