"""Settings, read from environment variables (see .env.example)."""
import os
from dataclasses import dataclass, field


def _keys(raw: str) -> list[str]:
    return [k.strip() for k in raw.split(",") if k.strip()]


@dataclass(frozen=True)
class Settings:
    # One or more hex-encoded Ed25519 public keys from TechWolf.
    # More than one during a key rotation window.
    public_keys: list[str] = field(default_factory=lambda: _keys(os.getenv("TW_WEBHOOK_PUBLIC_KEYS", "")))
    max_age_seconds: int = int(os.getenv("TW_MAX_AGE_SECONDS", "300"))  # docs: reject older than 5 minutes

    # SkillEngine API (client credentials flow).
    tenant: str = os.getenv("TW_TENANT", "acme")
    region: str = os.getenv("TW_REGION", "eu3")  # eu3 or us3
    client_id: str = os.getenv("TW_CLIENT_ID", "")
    client_secret: str = os.getenv("TW_CLIENT_SECRET", "")
    # Overrides, used to point at the local mock instead of the real tenant.
    api_base_url: str = os.getenv("TW_API_BASE_URL", "")
    token_url: str = os.getenv("TW_TOKEN_URL", "")

    db_path: str = os.getenv("TW_DB_PATH", "receiver.db")

    @property
    def base_url(self) -> str:
        return self.api_base_url or f"https://{self.tenant}.{self.region}.techwolf.ai"

    @property
    def audience(self) -> str:
        return f"{self.region}.techwolf.ai"

    @property
    def oauth_token_url(self) -> str:
        if self.token_url:
            return self.token_url
        return {
            "eu3": "https://techwolf.eu.auth0.com/oauth/token",
            "us3": "https://techwolf-us.us.auth0.com/oauth/token",
        }[self.region]
