"""Minimal SkillEngine API client: client-credentials token (cached) and GET with retries."""
import time

import httpx

from .config import Settings


class NotFound(Exception):
    pass


class SkillEngineClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=10)
        self._token: str | None = None
        self._token_expires = 0.0

    def _get_token(self) -> str:
        # Tokens last hours; reuse until shortly before expiry.
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        r = self.http.post(self.s.oauth_token_url, json={
            "client_id": self.s.client_id,
            "client_secret": self.s.client_secret,
            "audience": self.s.audience,
            "grant_type": "client_credentials",
            "tenant": self.s.tenant,
        })
        r.raise_for_status()
        body = r.json()
        self._token = body["access_token"]
        self._token_expires = time.time() + int(body.get("expires_in", 3600))
        return self._token

    def get(self, path: str, params: dict | None = None, attempts: int = 4) -> dict:
        for attempt in range(attempts):
            r = self.http.get(self.s.base_url + path, params=params or {},
                              headers={"Authorization": f"Bearer {self._get_token()}"})
            if r.status_code == 404:
                raise NotFound(path)
            if r.status_code == 401 and attempt == 0:
                self._token = None  # token revoked or expired early: refresh once
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                wait = r.headers.get("Retry-After")
                time.sleep(float(wait) if wait and wait.isdigit() else 0.5 * 2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"gave up on {path}")
