"""
MarketLens - News & Intelligence Service User Identity Helper
Owner: Member 3 (Financial News & Market Intelligence)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Optional

from fastapi import Header, HTTPException

DEFAULT_DEV_USER_ID = "demo-analyst"
MAX_USER_ID_LENGTH = 128


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _verify_hs256_token(
    header: dict[str, Any],
    payload: dict[str, Any],
    header_b64: str,
    payload_b64: str,
    sig_b64: str,
    secret: str,
) -> None:
    if header.get("alg") != "HS256":
        raise HTTPException(status_code=401, detail="Unsupported JWT signing algorithm.")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    )
    if not hmac.compare_digest(expected_sig, sig_b64):
        raise HTTPException(status_code=401, detail="Invalid access token.")
    exp = payload.get("exp")
    if exp is not None:
        try:
            if float(exp) < time.time():
                raise HTTPException(status_code=401, detail="Access token has expired.")
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=401, detail="Invalid token expiration claim.") from exc


def _parse_jwt_claims(token: str, *, secret: Optional[str]) -> Optional[dict[str, Any]]:
    parts = token.split(".")
    if len(parts) != 3:
        if secret:
            raise HTTPException(status_code=401, detail="Invalid access token.")
        return None

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        if secret:
            raise HTTPException(status_code=401, detail="Invalid access token.") from exc
        return None

    if not isinstance(header, dict) or not isinstance(payload, dict):
        if secret:
            raise HTTPException(status_code=401, detail="Invalid access token.")
        return None

    if secret:
        _verify_hs256_token(header, payload, header_b64, payload_b64, sig_b64, secret)

    return payload


def extract_user_id_from_authorization(authorization: Optional[str]) -> str:
    """Extract user_id from an Authorization Bearer JWT (`sub` or `user_id`), with dev fallback."""
    if not authorization or not authorization.strip():
        return DEFAULT_DEV_USER_ID

    raw = authorization.strip()
    if not raw.lower().startswith("bearer "):
        return DEFAULT_DEV_USER_ID

    token = raw[7:].strip()
    if not token:
        return DEFAULT_DEV_USER_ID

    secret = (os.getenv("JWT_SECRET") or "").strip() or None
    claims = _parse_jwt_claims(token, secret=secret)
    if not claims:
        return DEFAULT_DEV_USER_ID

    raw_user_id = claims.get("sub") or claims.get("user_id")
    if raw_user_id is None:
        if secret:
            raise HTTPException(status_code=401, detail="Token is missing user identity claim.")
        return DEFAULT_DEV_USER_ID

    user_id = str(raw_user_id).strip()
    if not user_id or len(user_id) > MAX_USER_ID_LENGTH:
        if secret:
            raise HTTPException(status_code=401, detail="Invalid user identifier in token.")
        return DEFAULT_DEV_USER_ID

    return user_id


def get_current_user_id(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> str:
    """FastAPI dependency returning the authenticated user's ID or the local dev fallback."""
    return extract_user_id_from_authorization(authorization)
