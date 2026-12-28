import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { apiClient, ApiError } from '@/services/apiClient';
import { newsService } from '@/services/newsService';

function mockJsonResponse(body: unknown, status: number = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

describe('newsService & apiClient', () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('fetches latest news with only contract-allowed params and forwards AbortSignal', async () => {
    const payload = {
      items: [],
      pagination: { page: 2, pageSize: 12, totalItems: 20, totalPages: 2 },
    };
    fetchMock.mockResolvedValueOnce(
      mockJsonResponse({ success: true, data: payload, error: null })
    );

    const controller = new AbortController();
    const result = await newsService.getLatestNews(
      { source: 'EconomyNext', category: 'Banking', page: 2, pageSize: 12 },
      controller.signal
    );

    expect(result).toEqual(payload);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [calledUrl, init] = fetchMock.mock.calls[0];
    expect(calledUrl).toBe(
      '/api/v1/news/latest?source=EconomyNext&category=Banking&page=2&pageSize=12'
    );
    expect(init.signal).toBe(controller.signal);
  });

  it('normalizes symbol and builds search query params cleanly', async () => {
    fetchMock.mockResolvedValueOnce(
      mockJsonResponse({
        success: true,
        data: {
          items: [],
          pagination: { page: 1, pageSize: 12, totalItems: 0, totalPages: 0 },
        },
        error: null,
      })
    );

    await newsService.searchNews({
      keyword: 'dividend',
      symbol: 'comb.n0000',
      from: '2026-12-01T00:00:00Z',
      to: '2026-12-20T23:59:59Z',
      sortBy: 'title',
      sortOrder: 'asc',
      page: 1,
      pageSize: 12,
    });

    const [calledUrl] = fetchMock.mock.calls[0];
    expect(calledUrl).toBe(
      '/api/v1/news/search?keyword=dividend&symbol=COMB.N0000&from=2026-12-01T00%3A00%3A00Z&to=2026-12-20T23%3A59%3A59Z&sortBy=title&sortOrder=asc&page=1&pageSize=12'
    );
  });

  it('fetches company news with symbol in path only and article detail with zero query params', async () => {
    fetchMock
      .mockResolvedValueOnce(
        mockJsonResponse({
          success: true,
          data: {
            items: [],
            pagination: { page: 1, pageSize: 5, totalItems: 0, totalPages: 0 },
          },
          error: null,
        })
      )
      .mockResolvedValueOnce(
        mockJsonResponse({
          success: true,
          data: {
            id: 'c47db4cf-674a-4d34-a8b5-740e5ab10d52',
            title: 'Test headline',
            source: 'EconomyNext',
            publishedAt: '2026-12-20T09:30:00Z',
            url: 'https://economynext.com/test',
            summary: 'Summary',
            companySymbols: ['COMB.N0000'],
            category: 'Banking',
          },
          error: null,
        })
      );

    await newsService.getCompanyNews('comb.n0000', { page: 1, pageSize: 5 });
    expect(fetchMock.mock.calls[0][0]).toBe(
      '/api/v1/news/companies/COMB.N0000?page=1&pageSize=5'
    );

    await newsService.getArticleById('c47db4cf-674a-4d34-a8b5-740e5ab10d52');
    expect(fetchMock.mock.calls[1][0]).toBe(
      '/api/v1/news/c47db4cf-674a-4d34-a8b5-740e5ab10d52'
    );
  });

  it('parses backend ApiResponse error envelopes into typed ApiError', async () => {
    fetchMock.mockResolvedValueOnce(
      mockJsonResponse(
        {
          success: false,
          data: null,
          error: {
            code: 'INVALID_SYMBOL',
            message: 'Invalid or unsupported company symbol: BAD',
          },
        },
        400
      )
    );

    await expect(newsService.getCompanyNews('BAD')).rejects.toMatchObject({
      name: 'ApiError',
      status: 400,
      code: 'INVALID_SYMBOL',
      message: 'Invalid or unsupported company symbol: BAD',
    });
  });

  it('preserves legacy fallbackData behavior on apiClient while rethrowing AbortError', async () => {
    fetchMock.mockResolvedValueOnce(mockJsonResponse({ detail: 'fail' }, 503));
    const fallback = [{ id: 'fallback' }];
    const res = await apiClient.get('/legacy/endpoint', fallback);
    expect(res).toEqual(fallback);

    const abortErr = Object.assign(new Error('Aborted'), { name: 'AbortError' });
    fetchMock.mockRejectedValueOnce(abortErr);
    await expect(apiClient.get('/legacy/endpoint', fallback)).rejects.toThrow(
      'Aborted'
    );

    expect(new ApiError(404, 'NOT_FOUND', 'Missing')).toBeInstanceOf(Error);
  });
});
