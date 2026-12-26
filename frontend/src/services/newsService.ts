import { apiClient, ApiError } from './apiClient';
import {
  MOCK_NEWS_ARTICLES,
  TRENDING_TICKERS,
  SECTOR_SENTIMENTS,
} from '@/data/mock/newsData';
import {
  CanonicalArticle,
  CompanyNewsParams,
  NewsArticle,
  NewsLatestParams,
  NewsSearchParams,
  PaginatedArticles,
} from '@/types';

export { ApiError };

const LATEST_ALLOWED_KEYS: readonly (keyof NewsLatestParams)[] = [
  'source',
  'category',
  'page',
  'pageSize',
];

const SEARCH_ALLOWED_KEYS: readonly (keyof NewsSearchParams)[] = [
  'keyword',
  'symbol',
  'source',
  'category',
  'from',
  'to',
  'sortBy',
  'sortOrder',
  'page',
  'pageSize',
];

const COMPANY_NEWS_ALLOWED_KEYS: readonly (keyof CompanyNewsParams)[] = [
  'source',
  'category',
  'from',
  'to',
  'sortBy',
  'sortOrder',
  'page',
  'pageSize',
];

function buildQueryString<T extends object>(
  params: T | undefined,
  allowedKeys: readonly (keyof T)[]
): string {
  if (!params) return '';
  const searchParams = new URLSearchParams();

  for (const key of allowedKeys) {
    const raw = params[key];
    if (raw === undefined || raw === null) continue;
    const strVal = String(raw).trim();
    if (!strVal) continue;
    searchParams.set(String(key), strVal);
  }

  const serialized = searchParams.toString();
  return serialized ? `?${serialized}` : '';
}

export const newsService = {
  /** GET /api/v1/news/latest */
  async getLatestNews(
    params?: NewsLatestParams,
    signal?: AbortSignal
  ): Promise<PaginatedArticles> {
    const qs = buildQueryString(params, LATEST_ALLOWED_KEYS);
    return apiClient.get<PaginatedArticles>(`/news/latest${qs}`, undefined, {
      signal,
    });
  },

  /** GET /api/v1/news/search */
  async searchNews(
    params?: NewsSearchParams,
    signal?: AbortSignal
  ): Promise<PaginatedArticles> {
    const normalized: NewsSearchParams | undefined = params
      ? {
          ...params,
          symbol: params.symbol ? params.symbol.trim().toUpperCase() : undefined,
        }
      : undefined;
    const qs = buildQueryString(normalized, SEARCH_ALLOWED_KEYS);
    return apiClient.get<PaginatedArticles>(`/news/search${qs}`, undefined, {
      signal,
    });
  },

  /** GET /api/v1/news/companies/{symbol} */
  async getCompanyNews(
    symbol: string,
    params?: CompanyNewsParams,
    signal?: AbortSignal
  ): Promise<PaginatedArticles> {
    const normalizedSymbol = symbol.trim().toUpperCase();
    const qs = buildQueryString(params, COMPANY_NEWS_ALLOWED_KEYS);
    return apiClient.get<PaginatedArticles>(
      `/news/companies/${encodeURIComponent(normalizedSymbol)}${qs}`,
      undefined,
      { signal }
    );
  },

  /** GET /api/v1/news/{article_id} (strictly zero query parameters) */
  async getArticleById(
    articleId: string,
    signal?: AbortSignal
  ): Promise<CanonicalArticle> {
    return apiClient.get<CanonicalArticle>(
      `/news/${encodeURIComponent(articleId.trim())}`,
      undefined,
      { signal }
    );
  },

  // Legacy mock-backed helpers retained for backward compatibility
  async getArticles(): Promise<NewsArticle[]> {
    return apiClient.get<NewsArticle[]>('/news/articles', MOCK_NEWS_ARTICLES);
  },

  async getTrendingTickers() {
    return apiClient.get('/news/trending', TRENDING_TICKERS);
  },

  async getSectorSentiment() {
    return apiClient.get('/news/sector-sentiment', SECTOR_SENTIMENTS);
  },
};
