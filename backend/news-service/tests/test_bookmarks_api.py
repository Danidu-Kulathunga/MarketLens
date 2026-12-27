"""Deterministic FastAPI TestClient tests for Saved Articles & Research Notes (news_bookmarks)."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Optional
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest

from app import routes as routes_module
from app.auth import DEFAULT_DEV_USER_ID, extract_user_id_from_authorization
from app.db import get_db
from app.main import app
from app.repository import AlreadyBookmarkedError, ArticleNotFoundError
from app.schemas import Article, NewsBookmark


class _DummyConn:
    """Stub DB connection injected via FastAPI dependency override."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_jwt(claims: dict, secret: str = "test-secret") -> str:
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url(json.dumps(claims).encode("utf-8"))
    sig = _b64url(
        hmac.new(
            secret.encode("utf-8"),
            f"{header}.{payload}".encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    return f"{header}.{payload}.{sig}"


class _InMemoryBookmarkStore:
    """In-memory repository emulator enforcing unique (user_id, article_id) and ownership."""

    def __init__(self, articles: dict[UUID, Article]) -> None:
        self.articles = articles
        self.records: dict[int, tuple[str, NewsBookmark]] = {}
        self.next_id = 1
        self.clock = datetime(2026, 12, 27, 8, 0, 0, tzinfo=timezone.utc)

    def _tick(self) -> datetime:
        self.clock += timedelta(seconds=1)
        return self.clock

    def create(
        self,
        conn,
        *,
        user_id: str,
        article_id: UUID,
        tag: str = "Research",
        note: str = "",
    ) -> NewsBookmark:
        article = self.articles.get(article_id)
        if article is None:
            raise ArticleNotFoundError(f"Missing article: {article_id}")

        for owner, existing in self.records.values():
            if owner == user_id and existing.article_id == article_id:
                raise AlreadyBookmarkedError("Already bookmarked")

        ts = self._tick()
        bookmark_id = self.next_id
        self.next_id += 1
        bookmark = NewsBookmark(
            id=bookmark_id,
            article_id=article_id,
            tag=tag,
            note=note,
            created_at=ts,
            updated_at=ts,
            article=article,
        )
        self.records[bookmark_id] = (user_id, bookmark)
        return bookmark

    def list(
        self,
        conn,
        *,
        user_id: str,
        tag: Optional[str] = None,
    ) -> list[NewsBookmark]:
        items = [
            bm
            for owner, bm in self.records.values()
            if owner == user_id and (tag is None or bm.tag == tag)
        ]
        items.sort(key=lambda b: (b.updated_at, b.id), reverse=True)
        return items

    def update(
        self,
        conn,
        *,
        user_id: str,
        bookmark_id: int,
        tag: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Optional[NewsBookmark]:
        entry = self.records.get(bookmark_id)
        if entry is None:
            return None
        owner, existing = entry
        if owner != user_id:
            return None

        updated = existing.model_copy(
            update={
                "tag": tag if tag is not None else existing.tag,
                "note": note if note is not None else existing.note,
                "updated_at": self._tick(),
            }
        )
        self.records[bookmark_id] = (owner, updated)
        return updated

    def delete(
        self,
        conn,
        *,
        user_id: str,
        bookmark_id: int,
    ) -> bool:
        entry = self.records.get(bookmark_id)
        if entry is None or entry[0] != user_id:
            return False
        del self.records[bookmark_id]
        return True


@pytest.fixture()
def bookmark_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)

    article_1 = Article(
        id=uuid4(),
        title="Commercial Bank net profit rises 25 pct in Q3",
        source="EconomyNext",
        published_at=datetime(2026, 12, 20, 9, 30, 0, tzinfo=timezone.utc),
        url="https://economynext.com/commercial-bank-q3-profit",
        summary="Strong net interest income drove earnings growth.",
        company_symbols=["COMB.N0000"],
        category="Banking",
    )
    article_2 = Article(
        id=uuid4(),
        title="CBSL holds overnight policy rate steady",
        source="EconomyNext",
        published_at=datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc),
        url="https://economynext.com/cbsl-policy-rate",
        summary="Inflation remains within target band.",
        company_symbols=[],
        category="Sri Lanka Macro",
    )
    store = _InMemoryBookmarkStore({article_1.id: article_1, article_2.id: article_2})

    monkeypatch.setattr(routes_module, "create_bookmark", store.create)
    monkeypatch.setattr(routes_module, "list_bookmarks", store.list)
    monkeypatch.setattr(routes_module, "update_bookmark", store.update)
    monkeypatch.setattr(routes_module, "delete_bookmark", store.delete)

    def _override_get_db():
        yield _DummyConn()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, store, article_1, article_2
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_bookmarks_full_crud_lifecycle_and_route_ordering(bookmark_env):
    client, _store, article_1, article_2 = bookmark_env

    # Empty initial list confirms GET /bookmarks is NOT matched as /{article_id}
    empty_resp = client.get("/api/v1/news/bookmarks")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"success": True, "data": [], "error": None}

    # 1. CREATE (POST -> 201) with whitespace-trimmed note and default dev user
    create_resp = client.post(
        "/api/v1/news/bookmarks",
        json={
            "articleId": str(article_1.id),
            "tag": "Bullish",
            "note": "  Strong NIM expansion in Q3.  ",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["success"] is True
    assert created["error"] is None
    bm1 = created["data"]
    assert bm1["id"] == 1
    assert bm1["articleId"] == str(article_1.id)
    assert bm1["tag"] == "Bullish"
    assert bm1["note"] == "Strong NIM expansion in Q3."
    assert bm1["createdAt"].endswith("Z")
    assert bm1["updatedAt"].endswith("Z")
    assert bm1["article"]["title"] == article_1.title
    assert bm1["article"]["companySymbols"] == ["COMB.N0000"]

    # Create second bookmark with default tag/note
    create_resp_2 = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_2.id)},
    )
    assert create_resp_2.status_code == 201
    bm2 = create_resp_2.json()["data"]
    assert bm2["tag"] == "Research"
    assert bm2["note"] == ""

    # 2. READ (GET -> 200) ordered by updatedAt DESC + tag filtering
    list_all = client.get("/api/v1/news/bookmarks")
    assert list_all.status_code == 200
    assert [item["id"] for item in list_all.json()["data"]] == [bm2["id"], bm1["id"]]

    list_bullish = client.get("/api/v1/news/bookmarks?tag=Bullish")
    assert list_bullish.status_code == 200
    assert [item["id"] for item in list_bullish.json()["data"]] == [bm1["id"]]

    # 3. UPDATE (PATCH -> 200) updates tag, note, and updatedAt ordering
    patch_resp = client.patch(
        f"/api/v1/news/bookmarks/{bm1['id']}",
        json={"tag": "Watch", "note": "  Re-check credit growth in Q4  "},
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()["data"]
    assert patched["tag"] == "Watch"
    assert patched["note"] == "Re-check credit growth in Q4"
    assert patched["updatedAt"] > bm1["updatedAt"]

    # Updated bookmark now appears first
    list_after_patch = client.get("/api/v1/news/bookmarks")
    assert [item["id"] for item in list_after_patch.json()["data"]] == [
        bm1["id"],
        bm2["id"],
    ]

    # 4. DELETE (DELETE -> 200 JSON)
    del_resp = client.delete(f"/api/v1/news/bookmarks/{bm1['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {
        "success": True,
        "data": {"deleted": True, "id": bm1["id"]},
        "error": None,
    }

    # Deleting again yields 404 BOOKMARK_NOT_FOUND
    del_again = client.delete(f"/api/v1/news/bookmarks/{bm1['id']}")
    assert del_again.status_code == 404
    assert del_again.json()["error"]["code"] == "BOOKMARK_NOT_FOUND"


def test_bookmarks_duplicate_and_nonexistent_article_errors(bookmark_env):
    client, _store, article_1, _article_2 = bookmark_env

    # Nonexistent article -> 404 ARTICLE_NOT_FOUND
    missing_resp = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(uuid4()), "tag": "Research"},
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "ARTICLE_NOT_FOUND"

    # First save succeeds
    first = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "tag": "Watch"},
    )
    assert first.status_code == 201

    # Duplicate save -> 409 ALREADY_BOOKMARKED
    dup = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "tag": "Bullish"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "ALREADY_BOOKMARKED"


def test_bookmarks_validation_errors(bookmark_env):
    client, _store, article_1, _article_2 = bookmark_env

    # Invalid tag on POST
    bad_tag = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "tag": "InvalidTag"},
    )
    assert bad_tag.status_code == 400
    assert bad_tag.json()["error"]["code"] == "VALIDATION_ERROR"

    # Note > 1000 chars on POST
    long_note = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "note": "x" * 1001},
    )
    assert long_note.status_code == 400
    assert long_note.json()["error"]["code"] == "VALIDATION_ERROR"

    # Invalid articleId UUID
    bad_uuid = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": "not-a-uuid"},
    )
    assert bad_uuid.status_code == 400
    assert bad_uuid.json()["error"]["code"] == "VALIDATION_ERROR"

    # Invalid tag filter & unsupported query param on GET
    bad_filter = client.get("/api/v1/news/bookmarks?tag=Nope")
    assert bad_filter.status_code == 400
    assert bad_filter.json()["error"]["code"] == "VALIDATION_ERROR"

    extra_param = client.get("/api/v1/news/bookmarks?unexpected=1")
    assert extra_param.status_code == 400
    assert extra_param.json()["error"]["code"] == "VALIDATION_ERROR"

    # Empty PATCH body (neither tag nor note provided)
    empty_patch = client.patch("/api/v1/news/bookmarks/1", json={})
    assert empty_patch.status_code == 400
    assert empty_patch.json()["error"]["code"] == "VALIDATION_ERROR"

    # Note > 1000 chars on PATCH
    long_patch = client.patch("/api/v1/news/bookmarks/1", json={"note": "y" * 1001})
    assert long_patch.status_code == 400
    assert long_patch.json()["error"]["code"] == "VALIDATION_ERROR"

    # Non-positive bookmark_id
    bad_id = client.delete("/api/v1/news/bookmarks/0")
    assert bad_id.status_code == 400
    assert bad_id.json()["error"]["code"] == "VALIDATION_ERROR"


def test_bookmarks_cross_user_ownership_isolation(bookmark_env):
    client, _store, article_1, _article_2 = bookmark_env

    alice_headers = {"Authorization": f"Bearer {_make_jwt({'sub': 'user-alice'})}"}
    bob_headers = {"Authorization": f"Bearer {_make_jwt({'user_id': 'user-bob'})}"}

    # Alice creates a bookmark
    alice_create = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "tag": "Bullish", "note": "Alice thesis"},
        headers=alice_headers,
    )
    assert alice_create.status_code == 201
    alice_bm_id = alice_create.json()["data"]["id"]

    # Bob does not see Alice's bookmark
    bob_list = client.get("/api/v1/news/bookmarks", headers=bob_headers)
    assert bob_list.status_code == 200
    assert bob_list.json()["data"] == []

    # Bob cannot update Alice's bookmark
    bob_patch = client.patch(
        f"/api/v1/news/bookmarks/{alice_bm_id}",
        json={"note": "Tampered"},
        headers=bob_headers,
    )
    assert bob_patch.status_code == 404
    assert bob_patch.json()["error"]["code"] == "BOOKMARK_NOT_FOUND"

    # Bob cannot delete Alice's bookmark
    bob_delete = client.delete(
        f"/api/v1/news/bookmarks/{alice_bm_id}",
        headers=bob_headers,
    )
    assert bob_delete.status_code == 404
    assert bob_delete.json()["error"]["code"] == "BOOKMARK_NOT_FOUND"

    # Bob can independently bookmark the same article
    bob_create = client.post(
        "/api/v1/news/bookmarks",
        json={"articleId": str(article_1.id), "tag": "Bearish", "note": "Bob thesis"},
        headers=bob_headers,
    )
    assert bob_create.status_code == 201
    assert bob_create.json()["data"]["id"] != alice_bm_id

    # Alice still sees only her own intact bookmark
    alice_list = client.get("/api/v1/news/bookmarks", headers=alice_headers)
    assert len(alice_list.json()["data"]) == 1
    assert alice_list.json()["data"][0]["note"] == "Alice thesis"


def test_auth_helper_dev_fallback_and_hs256_verification(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    assert extract_user_id_from_authorization(None) == DEFAULT_DEV_USER_ID
    assert extract_user_id_from_authorization("") == DEFAULT_DEV_USER_ID
    assert (
        extract_user_id_from_authorization(f"Bearer {_make_jwt({'sub': 'analyst-42'})}")
        == "analyst-42"
    )

    # When JWT_SECRET is configured, signature is enforced
    monkeypatch.setenv("JWT_SECRET", "super-secret-key")
    valid_token = _make_jwt({"sub": "analyst-99"}, secret="super-secret-key")
    assert extract_user_id_from_authorization(f"Bearer {valid_token}") == "analyst-99"

    bad_token = _make_jwt({"sub": "analyst-99"}, secret="wrong-secret")
    with pytest.raises(Exception) as exc_info:
        extract_user_id_from_authorization(f"Bearer {bad_token}")
    assert getattr(exc_info.value, "status_code", None) == 401
