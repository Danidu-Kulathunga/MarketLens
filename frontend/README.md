# MarketLens — Frontend Web Application

React 18 + TypeScript + Vite + Tailwind CSS frontend for MarketLens analyst dashboards, grounded AI chat, notifications, market exploration, portfolios, and news intelligence.

---

## 1. Tech Stack

- **Framework**: React 18, TypeScript, Vite 6
- **Styling & Icons**: Tailwind CSS, Lucide React
- **Charts**: Recharts
- **Testing**: Vitest 5, React Testing Library, `@testing-library/jest-dom`, `@testing-library/user-event`, `jsdom`

---

## 2. Sprint 1 Modules (Member 4: AI Assistant & Notifications UI)

### Shared API Layer (`src/services/`)
- `src/services/apiClient.ts` — Centralized HTTP client targeting `VITE_API_URL` (default `/api/v1`), automatic Bearer token injection, `ApiError` preserving HTTP `status`, backend `error.code`, and `details`, plus `get`, `post`, `put`, `patch`, and `delete` helpers.
- `src/services/aiService.ts` — Typed client for `POST /api/v1/ai/chat`, `GET /api/v1/ai/conversations`, `GET /api/v1/ai/conversations/{id}`, and `DELETE /api/v1/ai/conversations/{id}`.
- `src/services/notificationService.ts` — Typed client for `GET /api/v1/notifications`, `unread-count`, `markRead`, `markAllRead`, `archive`, `delete`, and `GET /api/v1/dashboard` (`notifications_summary` widget).

### AI Financial Assistant UI (`M4-07` — `src/features/ai/`)
Route: `/ai-analyst`

```text
src/features/ai/
├── AIAnalystPage.tsx                # Main page: history sidebar, chat stream, error recovery, disclaimer
├── components/
│   ├── AIChatComposer.tsx           # Accessible query form (Enter to send, Shift+Enter newline)
│   ├── AIChatMessageCard.tsx        # Visually separates Actual MarketLens Data, Calculated Values & AI Interpretation
│   └── ConversationSidebar.tsx      # Conversation history list, New Chat, and Delete conversation
└── __tests__/
    └── AIAnalystPage.test.tsx       # Component tests (loading, 3-section render, timeout/retry, missing-context, history)
```

Key guarantees:
- **Strict visual separation** between verified MarketLens data, deterministic calculated values, and cautious AI interpretation.
- **Persistent decision-support disclaimer** (informational only; not financial advice).
- **Graceful states**: empty prompts, loading skeleton, timeout (`504`) with **Retry**, missing-context (`422`) guidance, and provider-failure error messages without raw stack traces.
- **Accessible controls**: labeled inputs, `aria-live` status updates, and keyboard submission (`Enter`).

### Notifications UI & Dashboard Widget (`M4-08` — `src/features/notifications/`)
Route: `/notifications` (plus header bell in `TopHeader.tsx` and dashboard card in `DashboardPage.tsx`)

```text
src/features/notifications/
├── NotificationsPage.tsx                    # Full authenticated-user notification center
├── components/
│   ├── NotificationList.tsx                 # Reusable list: type badges, timestamps, non-color-only Unread/Read state
│   ├── NotificationBell.tsx                 # Header bell icon with numeric unread badge + dropdown actions
│   └── DashboardNotificationsCard.tsx       # Consumes M4-06 /api/v1/dashboard widget with partial-failure isolation
└── __tests__/
    └── Notifications.test.tsx               # Component tests (indicators, actions, header badge, dashboard partial failure, auth guard)
```

Key guarantees:
- **Non-color-only Read/Unread indicators**: icon (`Mail` / `MailOpen`), explicit text label (`Unread` / `Read`), badge, left accent border, and bold typography.
- **Full notification lifecycle**: mark single read, mark all read, archive, and delete — immediately syncing unread counters.
- **Resilient states**: empty state (`"No recent notifications"`), loading skeletons, error alert with **Retry**, and strict authenticated-user scoping (never fetches or renders notifications when logged out).

---

## 3. Environment Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VITE_API_URL` | `/api/v1` | Base URL for backend API requests (routed through Nginx Gateway in Docker or Vite dev server). |

> **Security Rule**: Never place third-party API keys (`LLM_API_KEY`, `TWELVE_DATA_API_KEY`, `NEWS_API_KEY`) or `JWT_SECRET` in `VITE_*` variables. All Vite environment variables are bundled into client-side JavaScript and are publicly readable in the browser.

---

## 4. Development, Testing & Build Commands

Run commands inside the `frontend/` directory:

```powershell
cd frontend

# Install dependencies cleanly (keeps frontend/package-lock.json in sync with CI)
npm install --workspaces=false

# Start Vite dev server (http://localhost:5173)
npm run dev

# Run all Vitest + React Testing Library component tests
npm test

# Type-check with TypeScript and build production bundle (matches GitHub Actions ci-frontend.yml)
npm run build
```

*(Note: The repo root declares npm workspaces, while `.github/workflows/ci-frontend.yml` runs `npm ci` inside `frontend/`. Always use `--workspaces=false` when installing or updating frontend packages so `frontend/package-lock.json` stays up to date.)*
