
# MarketLens — News Domain Model & API Contract v1

**Task:** M3-01  
**Version:** 1.0 (Draft)  
**Status:** Pending review and M1-01 contract alignment

## 1. Canonical Article Model

A canonical article is the standardized representation of a news article, regardless of which external news provider supplies it.

| Field | Type | Required | Description |
|---|---|---|---|
| id | UUID | Yes | Unique MarketLens article identifier |
| title | String | Yes | Article headline |
| source | String | Yes | News publisher or provider |
| publishedAt | ISO 8601 DateTime | Yes | Publication timestamp in UTC |
| url | String | Yes | Original article URL |
| summary | String | No | Short article summary |
| companySymbols | String[] | Yes | Related CSE stock symbols; empty array if none |
| category | String | No | News category, such as Economy or Banking |



## 2. Example Article

```json
{
  "id": "c47db4cf-674a-4d34-a8b5-740e5ab10d52",
  "title": "Commercial Bank announces quarterly financial results",
  "source": "EconomyNext",
  "publishedAt": "2026-11-17T09:30:00Z",
  "url": "https://example.com/news/commercial-bank-results",
  "summary": "Commercial Bank has published its latest quarterly financial results.",
  "companySymbols": ["COMB.N0000"],
  "category": "Banking"
}
```




## 3. News API Endpoints

**Base path:** `/api/v1` (plus root `/health`)

| Method | Endpoint | Response Model | Purpose |
|---|---|---|---|
| GET | `/health` | `HealthResponse` | Service liveness check (root path, outside `/api/v1`) |
| GET | `/news/latest` | `ApiResponse[PaginatedArticles]` | Retrieve the latest published articles |
| GET | `/news/search` | `ApiResponse[PaginatedArticles]` | Search articles using filters |
| GET | `/news/companies/{symbol}` | `ApiResponse[PaginatedArticles]` | Retrieve news related to a CSE company |
| GET | `/news/companies/{symbol}/context` | `ApiResponse[StockNewsContext]` | Retrieve deterministic 4-tier news intelligence context for a CSE company |
| POST | `/news/bookmarks` | `ApiResponse[NewsBookmark]` | Save an article with optional tag and research note (`201 Created`) |
| GET | `/news/bookmarks` | `ApiResponse[NewsBookmark[]]` | List the current user's saved articles (optional `tag` filter), ordered by `updatedAt` desc |
| PATCH | `/news/bookmarks/{bookmark_id}` | `ApiResponse[NewsBookmark]` | Update the `tag` and/or `note` on a bookmark owned by the current user |
| DELETE | `/news/bookmarks/{bookmark_id}` | `ApiResponse[BookmarkDeleteResult]` | Remove a bookmark owned by the current user (`200 OK`) |
| GET | `/news/{article_id}` | `ApiResponse[Article]` | Retrieve one article by its unique UUID |
| GET | `/news/sentiment/{symbol}` | `SentimentOverview` | Retrieve live PostgreSQL-aggregated sentiment & risk stats for a symbol |
| GET | `/news/articles` | `NewsArticle[]` | Legacy prototype mock route retained for `tests/test_news_service.py` compatibility |

> **Routing Note:** All news endpoints live under `/api/v1/news/` to align with `infrastructure/nginx/nginx.conf` routing (`news-service:8002`) and avoid colliding with future `/api/v1/companies/` market routes. In `app/routes.py`, `/companies/{symbol}/context` and `/bookmarks*` are registered before `/{article_id}` so path matching never collides.

### Example Requests

**1. Latest news**
GET /api/v1/news/latest

**2. Article details**
GET /api/v1/news/c47db4cf-674a-4d34-a8b5-740e5ab10d52

**3. Company news**
GET /api/v1/news/companies/COMB.N0000

**4. Company 4-tier news context**
GET /api/v1/news/companies/COMB.N0000/context?days=14

**5. Search news**
GET /api/v1/news/search?keyword=banking

**6. Company sentiment overview**
GET /api/v1/news/sentiment/COMB.N0000?days=30



## 4. Filtering, Sorting and Pagination

The `/news/latest`, `/news/search`, and `/news/companies/{symbol}` endpoints support applicable query parameters.

| Parameter | Type | Description |
|---|---|---|
| keyword | String | Search article titles and summaries |
| symbol | String | Filter by CSE stock symbol, e.g. COMB.N0000 |
| source | String | Filter by news source |
| category | String | Filter by news category |
| from | ISO 8601 DateTime | Earliest publication date (inclusive) |
| to | ISO 8601 DateTime | Latest publication date (inclusive) |
| sortBy | String | `publishedAt` (default), `title` |
| sortOrder | String | `desc` (default), `asc` |
| page | Integer | Page number, starting at 1 (default: 1) |
| pageSize | Integer | Number of articles per page (default: 20, maximum: 100) |

### Supported Parameters by Endpoint

| Endpoint | Accepted Query Parameters | Notes |
|---|---|---|
| `GET /news/latest` | `source`, `category`, `page`, `pageSize` | Always sorted by `publishedAt` desc, `id` desc |
| `GET /news/companies/{symbol}` | `source`, `category`, `from`, `to`, `sortBy`, `sortOrder`, `page`, `pageSize` | No `symbol` query param, since `{symbol}` is in the path |
| `GET /news/companies/{symbol}/context` | `days` (`1..30`, default `14`) | Deterministic 4-tier context ranking (`stock`, `sector`, `sri_lanka`, `global`) |
| `GET /news/search` | `keyword`, `symbol`, `source`, `category`, `from`, `to`, `sortBy`, `sortOrder`, `page`, `pageSize` | Supports full filtering, sorting, and pagination |
| `GET /news/{article_id}` | None | Retrieves a single article by UUID |
| `POST /news/bookmarks` | None | JSON body `{ articleId, tag?, note? }` |
| `GET /news/bookmarks` | `tag` (`Research` \| `Watch` \| `Bullish` \| `Bearish`) | Lists current user's bookmarks joined with canonical article summary |
| `PATCH /news/bookmarks/{bookmark_id}` | None | JSON body `{ tag?, note? }` (at least one field required) |
| `DELETE /news/bookmarks/{bookmark_id}` | None | Deletes bookmark owned by current user |
| `GET /news/sentiment/{symbol}` | `days` (`1..365`, default `30`) | Aggregates non-market-wrap articles over the trailing window |
| `GET /news/articles` | `ticker`, `limit` | Legacy prototype mock endpoint |

### Example Requests

**Search with multiple filters:**

GET /api/v1/news/search?keyword=banking&source=EconomyNext&from=2026-11-01T00:00:00Z

**Company news, newest first:**

GET /api/v1/news/companies/COMB.N0000?sortBy=publishedAt&sortOrder=desc

**Retrieve the second page:**

GET /api/v1/news/latest?page=2&pageSize=20

### Rules

- Date/time values use ISO 8601 with UTC timezone.
- `from` must be earlier than or equal to `to`.
- Invalid filters or pagination values return a validation error.
- Sorting by `publishedAt` uses article ID as a secondary key for stable ordering.
- Unsupported query parameters should be rejected with a validation error.



## 5. API Response Format and Error Handling

News APIs follow the shared M1-01 response envelope.

### Successful Response Example

```json
{
  "success": true,
  "data": {
    "id": "c47db4cf-674a-4d34-a8b5-740e5ab10d52",
    "title": "Commercial Bank announces quarterly financial results",
    "source": "EconomyNext",
    "publishedAt": "2026-11-17T09:30:00Z",
    "url": "https://example.com/news/commercial-bank-results",
    "summary": "Commercial Bank has published its latest quarterly financial results.",
    "companySymbols": ["COMB.N0000"],
    "category": "Banking"
  },
  "error": null
}
```

### Error Response Example

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "NOT_FOUND",
    "message": "The requested article was not found."
  }
}
```

### Standard Error Codes

| Error Code | HTTP Status | Description |
|---|---|---|
| VALIDATION_ERROR | `400` | Invalid search filters, dates, UUIDs, pagination, or unsupported query parameters |
| NOT_FOUND | `404` | Requested article or company symbol does not exist |
| ARTICLE_NOT_FOUND | `404` | Target article does not exist when creating a bookmark |
| BOOKMARK_NOT_FOUND | `404` | Bookmark does not exist or is owned by another user |
| ALREADY_BOOKMARKED | `409` | Article is already saved by the current user |
| INVALID_SYMBOL | `400` | Invalid or unsupported company symbol format (expected e.g. `COMB.N0000`) |
| PROVIDER_ERROR | `502` | External news provider encountered an error |
| INTERNAL_SERVER_ERROR | `500` | Unexpected server error (full traceback logged server-side) |

All FastAPI validation errors (`RequestValidationError`), `StarletteHTTPException` responses, and unhandled server exceptions return the standard `ApiResponse` error envelope.

### Contract Alignment

The response structure and error codes are based on the M1-01 Trello requirements.

Two response envelopes currently exist in the repository:
- `docs/development/API_INTEGRATION.md` and `frontend/src/services/apiClient.ts` (`{ "status": "success", "data": ..., "meta": ... }`)
- `MARKETLENS_PROJECT_CONTEXT.md` and the M1-01 Trello draft (`{ "success": true, "data": ..., "error": null }`)

Before merging, Member 1 must confirm the canonical response envelope (including pagination metadata and HTTP status mappings), and Member 4/5 (downstream consumers) must confirm the canonical Article fields.


## 6. Paginated News Response

Example response for:

`GET /api/v1/news/latest?page=1&pageSize=20`

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "c47db4cf-674a-4d34-a8b5-740e5ab10d52",
        "title": "Commercial Bank announces quarterly financial results",
        "source": "EconomyNext",
        "publishedAt": "2026-11-17T09:30:00Z",
        "url": "https://example.com/news/commercial-bank-results",
        "summary": "Commercial Bank has published its latest quarterly financial results.",
        "companySymbols": ["COMB.N0000"],
        "category": "Banking"
      }
    ],
    "pagination": {
      "page": 1,
      "pageSize": 20,
      "totalItems": 54,
      "totalPages": 3
    }
  },
  "error": null
}
```

### Pagination Rules

- `items` contains the articles returned for the requested page.
- `totalItems` represents the number of matching articles.
- `totalPages` is calculated from `totalItems` and `pageSize`.
- Empty results return an empty `items` array.
- The pagination structure is provisional until confirmed with M1-01.


## 7. Intelligence Context & Sentiment Endpoints

### `GET /api/v1/news/companies/{symbol}/context?days=14`

Returns `ApiResponse[StockNewsContext]` with `camelCase` fields:

- `companyProfile`: `symbol`, `name`, `baseSymbol`, `gicsSectorCode`, `gicsSectorName`, `secondarySectors`, `operatingSegments`, `macroSensitivities`
- `windowDays`: Lookback window (`1..30`)
- `generatedAt`: UTC ISO 8601 timestamp ending in `Z`
- `tierCounts`: Counts by tier (`stock`, `sector`, `sri_lanka`, `global`)
- `droppedNoiseCounts`: Filtered noise counts by tier
- `dedupedStoryCount`: Near-duplicate stories suppressed by 48-hour Jaccard deduplication
- `contextHashSha256`: Deterministic SHA-256 fingerprint of the selected context
- `items`: Ranked `NewsContextItem[]` (`refId`, `tier`, `articleId`, `source`, `publishedAt`, `title`, `summary`, `url`, `sectorCodes`, `eventTypes`, `polarityScore`, `uncertaintyRiskScore`, `relevanceScore`, `selectionReason`)

### `GET /api/v1/news/sentiment/{symbol}?days=30`

Returns `SentimentOverview` (direct JSON object for backward compatibility with existing consumers/tests):

- `symbol`, `overall_sentiment` (`bullish` | `bearish` | `neutral`), `average_score`, `article_count`, `bullish_pct`, `bearish_pct`, `neutral_pct`, `avg_uncertainty_risk`, `window_days`


## 8. Saved Articles & Research Notes (`news_bookmarks`)

User identity is extracted from the `Authorization: Bearer <jwt>` header (`sub` or `user_id` claim), falling back to `"demo-analyst"` in unauthenticated local development. All bookmark operations are strictly scoped to the resolved `user_id`.

### Allowed Tag Values

`Research` (default) | `Watch` | `Bullish` | `Bearish`

### Endpoints

1. **`POST /api/v1/news/bookmarks` (`201 Created`)**
   - Body: `{ "articleId": "<uuid>", "tag": "Research", "note": "Optional note (max 1000 chars)" }`
   - Errors: `400 VALIDATION_ERROR`, `404 ARTICLE_NOT_FOUND`, `409 ALREADY_BOOKMARKED`
   - Returns `ApiResponse[NewsBookmark]` with joined canonical `article`.

2. **`GET /api/v1/news/bookmarks?tag=Bullish` (`200 OK`)**
   - Optional `tag` filter (`Research`, `Watch`, `Bullish`, `Bearish`).
   - Returns `ApiResponse[NewsBookmark[]]` ordered by `updatedAt DESC, id DESC`.

3. **`PATCH /api/v1/news/bookmarks/{bookmark_id}` (`200 OK`)**
   - Body: `{ "tag"?: "...", "note"?: "..." }` (at least one field required; `note` trimmed, max 1000 chars).
   - Updates `updatedAt` and enforces ownership.
   - Errors: `400 VALIDATION_ERROR`, `404 BOOKMARK_NOT_FOUND`.

4. **`DELETE /api/v1/news/bookmarks/{bookmark_id}` (`200 OK`)**
   - Enforces ownership and returns `{ "success": true, "data": { "deleted": true, "id": 12 }, "error": null }`.
   - Errors: `400 VALIDATION_ERROR`, `404 BOOKMARK_NOT_FOUND`.

### Example `NewsBookmark` Payload

```json
{
  "success": true,
  "data": {
    "id": 12,
    "articleId": "c47db4cf-674a-4d34-a8b5-740e5ab10d52",
    "tag": "Bullish",
    "note": "Strong NIM expansion; revisit ahead of Q4 earnings.",
    "createdAt": "2026-12-27T08:00:00Z",
    "updatedAt": "2026-12-27T08:15:00Z",
    "article": {
      "id": "c47db4cf-674a-4d34-a8b5-740e5ab10d52",
      "title": "Commercial Bank announces quarterly financial results",
      "source": "EconomyNext",
      "publishedAt": "2026-11-17T09:30:00Z",
      "url": "https://example.com/news/commercial-bank-results",
      "summary": "Commercial Bank has published its latest quarterly financial results.",
      "companySymbols": ["COMB.N0000"],
      "category": "Banking"
    }
  },
  "error": null
}
```
