"""Shopee Open Platform v2 authentication.

Handles HMAC-SHA256 request signing and the access_token/refresh_token
lifecycle (access_token expires after 4h, refresh_token after 30 days).
Credentials are loaded from environment variables only - never hardcode
PARTNER_ID / PARTNER_KEY / SHOP_ID / tokens in source.
"""
import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

ACCESS_TOKEN_TTL_SEC = 4 * 60 * 60
REFRESH_TOKEN_TTL_SEC = 30 * 24 * 60 * 60
REFRESH_MARGIN_SEC = 5 * 60  # refresh this long before actual expiry, to be safe

# Tokens rotate on every refresh, so they're persisted here rather than back into
# .env. The initial values in .env (ACCESS_TOKEN/REFRESH_TOKEN, from the one-time
# OAuth authorization flow) only seed this store on first run.
TOKEN_STORE_PATH = Path(os.getenv("SHOPEE_TOKEN_STORE", "data/token_store.json"))


class ShopeeAuthError(Exception):
    """Raised for missing credentials or a failed token refresh."""


class ShopeeAuth:
    """HMAC signing + access/refresh token lifecycle for Shopee Open Platform v2."""

    def __init__(self):
        self.partner_id = self._require_env("PARTNER_ID")
        self.partner_key = self._require_env("PARTNER_KEY")
        self.shop_id = self._require_env("SHOP_ID")
        self.base_url = os.getenv("SHOPEE_OPENAPI_BASE_URL", "https://partner.shopeemobile.com")
        self._tokens = self._load_tokens()

    @staticmethod
    def _require_env(key: str) -> str:
        value = os.getenv(key)
        if not value:
            raise ShopeeAuthError(f"Missing required environment variable: {key}")
        return value

    def _load_tokens(self) -> dict:
        if TOKEN_STORE_PATH.exists():
            with open(TOKEN_STORE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)

        access_token = os.getenv("ACCESS_TOKEN")
        refresh_token = os.getenv("REFRESH_TOKEN")
        if not access_token or not refresh_token:
            raise ShopeeAuthError(
                "No stored tokens found and ACCESS_TOKEN/REFRESH_TOKEN are not set in .env. "
                "Complete the Shopee OAuth authorization flow first to obtain them."
            )
        now = time.time()
        tokens = {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "obtained_at": now,
            "expires_at": now + ACCESS_TOKEN_TTL_SEC,
        }
        self._save_tokens(tokens)
        return tokens

    def _save_tokens(self, tokens: dict) -> None:
        TOKEN_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(TOKEN_STORE_PATH, "w", encoding="utf-8") as f:
            json.dump(tokens, f, indent=2)

    def _sign(self, api_path: str, timestamp: int, include_token: bool) -> str:
        """base = partner_id + api_path + timestamp [+ access_token + shop_id], HMAC-SHA256 with partner_key."""
        base = f"{self.partner_id}{api_path}{timestamp}"
        if include_token:
            base += f"{self._tokens['access_token']}{self.shop_id}"
        return hmac.new(
            self.partner_key.encode("utf-8"), base.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def _needs_refresh(self) -> bool:
        return time.time() >= (self._tokens["expires_at"] - REFRESH_MARGIN_SEC)

    def get_access_token(self) -> str:
        """Return a valid access_token, refreshing first if it's near expiry."""
        if self._needs_refresh():
            self.refresh_access_token()
        return self._tokens["access_token"]

    def refresh_access_token(self) -> None:
        """Exchange refresh_token for a new access_token (unsigned-with-token call, per Shopee v2 spec)."""
        api_path = "/api/v2/auth/access_token/get"
        timestamp = int(time.time())
        sign = self._sign(api_path, timestamp, include_token=False)
        url = f"{self.base_url}{api_path}"
        params = {"partner_id": self.partner_id, "timestamp": timestamp, "sign": sign}
        body = {
            "refresh_token": self._tokens["refresh_token"],
            "shop_id": int(self.shop_id),
            "partner_id": int(self.partner_id),
        }

        logger.info("Refreshing Shopee Open Platform access token")
        resp = requests.post(url, params=params, json=body, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data.get("error"):
            raise ShopeeAuthError(f"Token refresh failed: {data.get('message', data)}")

        now = time.time()
        self._tokens = {
            "access_token": data["access_token"],
            "refresh_token": data["refresh_token"],
            "obtained_at": now,
            "expires_at": now + data.get("expire_in", ACCESS_TOKEN_TTL_SEC),
        }
        self._save_tokens(self._tokens)
        logger.info("Access token refreshed, valid until %s", time.ctime(self._tokens["expires_at"]))

    def build_signed_params(self, api_path: str, include_token: bool = True) -> dict:
        """Common query params for a v2 call: partner_id, timestamp, sign[, access_token, shop_id]."""
        if include_token:
            self.get_access_token()  # ensure fresh before signing
        timestamp = int(time.time())
        sign = self._sign(api_path, timestamp, include_token=include_token)
        params = {"partner_id": self.partner_id, "timestamp": timestamp, "sign": sign}
        if include_token:
            params["access_token"] = self._tokens["access_token"]
            params["shop_id"] = self.shop_id
        return params


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    auth = ShopeeAuth()
    logger.info("Loaded partner_id=%s shop_id=%s", auth.partner_id, auth.shop_id)
    logger.info("Access token needs refresh: %s", auth._needs_refresh())
    sample_params = auth.build_signed_params("/api/v2/product/get_category")
    logger.info("Sample signed params: %s", {k: v for k, v in sample_params.items() if k != "access_token"})
