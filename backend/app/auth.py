"""Single-user password authentication with signed HttpOnly cookies."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from threading import Lock

from fastapi import HTTPException, Request

from app.config import Settings

COOKIE_NAME = "tam_auth"
_WINDOW_SECONDS = 300
_MAX_FAILURES = 10


class AuthManager:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self._lock = Lock()
        self._key: bytes | None = None
        self._failures: dict[str, list[float]] = defaultdict(list)

    @property
    def enabled(self) -> bool:
        return self.cfg.auth_enabled

    def _signing_key(self) -> bytes:
        with self._lock:
            if self._key is not None:
                return self._key
            configured = self.cfg.auth_secret.get_secret_value().strip()
            if configured:
                self._key = hashlib.sha256(b"tam-auth-v1:" + configured.encode("utf-8")).digest()
                return self._key
            secret_path = Path(self.cfg.data_dir) / ".auth_secret"
            secret_path.parent.mkdir(parents=True, exist_ok=True)
            if secret_path.exists():
                raw = secret_path.read_bytes().strip()
            else:
                raw = secrets.token_bytes(32)
                secret_path.write_bytes(raw)
                if os.name != "nt":
                    try:
                        os.chmod(secret_path, 0o600)
                    except OSError:
                        pass
            self._key = hashlib.sha256(b"tam-auth-v1:" + raw).digest()
            return self._key

    def _client_id(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
        return request.client.host if request.client else "unknown"

    def _check_rate_limit(self, client_id: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [t for t in self._failures[client_id] if now - t < _WINDOW_SECONDS]
            self._failures[client_id] = recent
            if len(recent) >= _MAX_FAILURES:
                raise HTTPException(
                    429, "Thử sai quá nhiều lần. Vui lòng đợi vài phút rồi thử lại."
                )

    def _record_failure(self, client_id: str) -> None:
        with self._lock:
            self._failures[client_id].append(time.monotonic())

    def _clear_failures(self, client_id: str) -> None:
        with self._lock:
            self._failures.pop(client_id, None)

    def verify_password(self, request: Request, password: str) -> bool:
        if not self.enabled:
            return True
        client_id = self._client_id(request)
        self._check_rate_limit(client_id)
        expected = self.cfg.app_password.get_secret_value().strip()
        ok = hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8"))
        if ok:
            self._clear_failures(client_id)
        else:
            self._record_failure(client_id)
        return ok

    def issue_token(self) -> str:
        exp = int(time.time()) + self.cfg.auth_session_days * 86400
        nonce = secrets.token_hex(16)
        payload = f"{exp}.{nonce}"
        sig = hmac.new(self._signing_key(), payload.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify_token(self, token: str | None) -> bool:
        if not token:
            return False
        parts = token.split(".")
        if len(parts) != 3:
            return False
        exp_str, nonce, sig = parts
        if not exp_str.isdigit() or len(nonce) != 32:
            return False
        if int(exp_str) <= int(time.time()):
            return False
        payload = f"{exp_str}.{nonce}"
        expected = hmac.new(
            self._signing_key(), payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(sig, expected)

    def is_authenticated(self, cookies: Mapping[str, str]) -> bool:
        if not self.enabled:
            return True
        return self.verify_token(cookies.get(COOKIE_NAME))

    def cookie_kwargs(self, request: Request) -> dict:
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme
        return {
            "key": COOKIE_NAME,
            "httponly": True,
            "samesite": "lax",
            "secure": self.cfg.cookie_secure or proto == "https",
            "max_age": self.cfg.auth_session_days * 86400,
            "path": "/",
        }
