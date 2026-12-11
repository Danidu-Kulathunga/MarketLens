# MarketLens — Member 4 Database Schema & ER Diagram (M4-02)

This document describes the relational schema owned by **Member 4** (AI Chatbot, Analyses, Request Telemetry, and Notifications) managed via Alembic migrations in `ai/alembic/`.

All 5 tables live in the shared PostgreSQL database (`marketlens`) and reference the pre-existing `users` table defined in `infrastructure/scripts/init-db.sql`.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    users {
        uuid id PK
        varchar email UK
        varchar password_hash
        varchar full_name
        varchar role
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    ai_conversations {
        uuid id PK
        uuid user_id FK
        varchar title
        timestamptz created_at
        timestamptz updated_at
    }

    ai_messages {
        uuid id PK
        uuid conversation_id FK
        uuid user_id FK
        varchar role
        text content
        jsonb actual_data
        jsonb calculated_values
        jsonb ai_interpretation
        jsonb context_sources
        timestamptz created_at
    }

    ai_analyses {
        uuid id PK
        uuid user_id FK
        uuid message_id FK
        varchar symbol
        jsonb actual_data
        jsonb calculated_values
        jsonb ai_interpretation
        text disclaimer
        timestamptz created_at
    }

    ai_request_history {
        uuid id PK
        uuid user_id FK
        uuid conversation_id FK
        varchar provider
        varchar model
        varchar status
        varchar error_code
        int latency_ms
        int prompt_tokens
        int completion_tokens
        timestamptz created_at
    }

    notifications {
        uuid id PK
        uuid user_id FK
        varchar type
        varchar title
        text message
        varchar link
        timestamptz read_at
        timestamptz archived_at
        timestamptz created_at
    }

    users ||--o{ ai_conversations : "owns"
    users ||--o{ ai_messages : "owns"
    users ||--o{ ai_analyses : "owns"
    users ||--o{ ai_request_history : "initiates"
    users ||--o{ notifications : "receives"
    ai_conversations ||--o{ ai_messages : "contains"
    ai_messages |o--o{ ai_analyses : "linked_to"
    ai_conversations |o--o{ ai_request_history : "logged_for"
```

---

## 2. Foreign Key & Cascade Policies

| Child Table | Foreign Key | Referenced Table | On Delete Policy | Reason |
| :--- | :--- | :--- | :--- | :--- |
| `ai_conversations` | `user_id` | `users(id)` | `CASCADE` | Removing a user removes their private chats |
| `ai_messages` | `conversation_id` | `ai_conversations(id)` | `CASCADE` | Deleting a conversation deletes its child messages |
| `ai_messages` | `user_id` | `users(id)` | `CASCADE` | Enforces direct message-level ownership per user |
| `ai_analyses` | `user_id` | `users(id)` | `CASCADE` | Analyses belong strictly to the owning user |
| `ai_analyses` | `message_id` | `ai_messages(id)` | `SET NULL` | Preserves saved symbol analyses if a chat is deleted |
| `ai_request_history` | `user_id` | `users(id)` | `CASCADE` | Ties operational LLM telemetry to user ID only (no PII/secrets) |
| `ai_request_history` | `conversation_id` | `ai_conversations(id)` | `SET NULL` | Preserves latency/token audit logs if a chat is deleted |
| `notifications` | `user_id` | `users(id)` | `CASCADE` | Notifications belong strictly to the recipient user |

---

## 3. Ownership Enforcement & Indexing Strategy

### User Ownership Rules
- Every table includes a non-null `user_id` Foreign Key to `users(id)`.
- Both `AIRepository` and `NotificationRepository` enforce `WHERE id = :id AND user_id = :authenticated_user_id` on every read, write, update, archive, and delete operation to prevent cross-user access (BOLA / IDOR).

### Indexes
| Table | Index Name | Columns | Purpose |
| :--- | :--- | :--- | :--- |
| `notifications` | `idx_notifications_user_read` | `(user_id, read_at)` | Fast unread count (`read_at IS NULL`) and per-user listing |
| `ai_conversations` | `idx_ai_conversations_user_created` | `(user_id, created_at)` | Paginated conversation history per user |
| `ai_messages` | `idx_ai_messages_conv_user` | `(conversation_id, user_id)` | Owner-scoped chronological message retrieval |
| `ai_analyses` | `idx_ai_analyses_user_symbol` | `(user_id, symbol)` | Fast lookup of prior symbol analyses |
| `ai_request_history` | `idx_ai_request_history_user_created` | `(user_id, created_at)` | Recent LLM latency/error telemetry queries |

---

## 4. Running Migrations Locally (Docker)

```bash
# Apply Member 4 migrations on PostgreSQL
docker compose exec ai-service alembic upgrade head

# Roll back Member 4 migrations cleanly
docker compose exec ai-service alembic downgrade base

# Verify tables and notifications index
docker compose exec postgres psql -P pager=off -U marketlens_admin -d marketlens -c "\dt" -c "\d notifications"
```
