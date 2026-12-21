"""EconomyNext WordPress REST API news fetcher."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import re
import time
from typing import Any, Optional

import requests

from app.intelligence.classifier import ECONOMYNEXT_CATEGORIES

ECONOMYNEXT_WP_POSTS_URL = "https://economynext.com/wp-json/wp/v2/posts"
ECONOMYNEXT_WP_FIELDS = (
    "id,date,date_gmt,modified,modified_gmt,slug,link,title,excerpt,content,categories,tags"
)

HTTP_HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, */*",
}

COLOMBO_TZ = timezone(timedelta(hours=5, minutes=30))

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(raw: Optional[str]) -> str:
    """Strip HTML tags, decode HTML entities, and collapse whitespace cleanly."""
    if not raw:
        return ""
    txt = html.unescape(str(raw))
    txt = _HTML_TAG_RE.sub(" ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def _parse_iso_datetime(raw: Optional[str], default_tz: timezone) -> Optional[datetime]:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    try:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=default_tz)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def parse_published_at(
    date_gmt: Optional[str],
    date_lkt: Optional[str] = None,
) -> datetime:
    """Parse WordPress `date_gmt` (UTC) falling back to `date` (Asia/Colombo) or UTC now."""
    parsed = _parse_iso_datetime(date_gmt, timezone.utc)
    if parsed is not None:
        return parsed
    parsed = _parse_iso_datetime(date_lkt, COLOMBO_TZ)
    if parsed is not None:
        return parsed
    return datetime.now(timezone.utc)


def fetch_economynext_posts(
    session: Optional[requests.Session] = None,
    *,
    days_back: int = 14,
    delay_s: float = 0.3,
    timeout_s: float = 25.0,
    max_retries: int = 2,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch recent EconomyNext posts via WP REST API and filter locally by ECONOMYNEXT_CATEGORIES.

    Filtering locally avoids heavy multi-category WordPress tax_query JOINs while returning the
    exact curated category subset cleanly with polite inter-page pacing and retry backoff.
    """
    if days_back < 1:
        raise ValueError("days_back must be >= 1")

    owns_session = session is None
    sess = session if session is not None else requests.Session()
    if owns_session:
        sess.headers.update(HTTP_HEADERS)

    after_dt = datetime.now(timezone.utc) - timedelta(days=days_back)
    after_iso = after_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    allowed_cat_ids = set(ECONOMYNEXT_CATEGORIES.keys())

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    skipped_uncategorized = 0
    page = 1
    pages_fetched = 0
    total_pages = 1

    try:
        while True:
            if page > 1 and delay_s > 0:
                time.sleep(delay_s)

            params = {
                "after": after_iso,
                "per_page": 50,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": ECONOMYNEXT_WP_FIELDS,
            }

            resp: Optional[requests.Response] = None
            last_exc: Optional[Exception] = None
            for attempt in range(max_retries + 1):
                try:
                    r = sess.get(
                        ECONOMYNEXT_WP_POSTS_URL,
                        params=params,
                        headers=HTTP_HEADERS,
                        timeout=timeout_s,
                    )
                    if r.status_code in (200, 400):
                        resp = r
                        break
                    if r.status_code == 429 or r.status_code >= 500:
                        last_exc = RuntimeError(f"HTTP {r.status_code} on page={page}")
                    else:
                        r.raise_for_status()
                except requests.RequestException as exc:
                    last_exc = exc

                if attempt < max_retries:
                    time.sleep(1.5 * (2 ** attempt))

            if resp is None:
                raise RuntimeError(f"EconomyNext fetch failed at page={page}: {last_exc}")

            if resp.status_code == 400:
                break

            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break

            pages_fetched += 1
            try:
                total_pages = int(resp.headers.get("X-WP-TotalPages", page))
            except ValueError:
                total_pages = page

            for post in batch:
                ext_id = str(post.get("id") or "").strip()
                if not ext_id or ext_id in seen_ids:
                    continue
                seen_ids.add(ext_id)

                wp_cats = [
                    int(c) for c in (post.get("categories") or []) if str(c).isdigit()
                ]
                if not (set(wp_cats) & allowed_cat_ids):
                    skipped_uncategorized += 1
                    continue

                raw_title = (post.get("title") or {}).get("rendered") or ""
                raw_excerpt = (post.get("excerpt") or {}).get("rendered") or ""
                raw_content = (post.get("content") or {}).get("rendered") or ""

                title = strip_html(raw_title)
                summary = strip_html(raw_excerpt) or None
                content = strip_html(raw_content) or (summary or title)
                url = str(post.get("link") or "").strip()
                if not title or not url:
                    continue

                published_at = parse_published_at(post.get("date_gmt"), post.get("date"))
                wp_tags = [int(t) for t in (post.get("tags") or []) if str(t).isdigit()]

                items.append(
                    {
                        "external_id": ext_id,
                        "url": url,
                        "title": title,
                        "summary": summary,
                        "content": content,
                        "raw_html": str(raw_content),
                        "published_at": published_at,
                        "wp_category_ids": wp_cats,
                        "wp_tags": wp_tags,
                        "slug": post.get("slug"),
                        "date_lkt": post.get("date"),
                        "modified_gmt": post.get("modified_gmt"),
                    }
                )

            if page >= total_pages:
                break
            page += 1
    finally:
        if owns_session:
            sess.close()

    stats: dict[str, Any] = {
        "status": "ok",
        "pages_fetched": pages_fetched,
        "total_pages": total_pages,
        "items_fetched": len(items),
        "skipped_outside_curated_categories": skipped_uncategorized,
        "after_utc": after_iso,
    }
    return items, stats
