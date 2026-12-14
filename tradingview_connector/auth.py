"""Authentication for TradingView.

TradingView data sessions take an ``auth_token``. Anonymous users get
``unauthorized_user_token``, which works for most symbols but may give delayed
data and fewer bars. Signing in with a username and password returns a
personal token that unlocks the account's data subscriptions.
"""

import os
from typing import Optional

import requests

ANONYMOUS_TOKEN = "unauthorized_user_token"
SIGNIN_URL = "https://www.tradingview.com/accounts/signin/"


class AuthenticationError(RuntimeError):
    """Raised when signing in to TradingView fails."""


class TradingViewAuth:
    """Resolve the auth token used by data sessions.

    Credentials are taken from the arguments, else from the environment:
    ``TRADINGVIEW_AUTH_TOKEN``, or ``TRADINGVIEW_USERNAME`` and
    ``TRADINGVIEW_PASSWORD``. With none of these, the anonymous token is used.
    """

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        auth_token: Optional[str] = None,
        session: Optional[requests.Session] = None,
    ):
        self.username = username or os.getenv("TRADINGVIEW_USERNAME")
        self.password = password or os.getenv("TRADINGVIEW_PASSWORD")
        self._token = auth_token or os.getenv("TRADINGVIEW_AUTH_TOKEN")
        self._session = session

    @property
    def has_credentials(self) -> bool:
        return bool(self.username and self.password)

    def is_authenticated(self) -> bool:
        """True when a personal (non-anonymous) token is available or obtainable."""
        return bool(self._token and self._token != ANONYMOUS_TOKEN) or self.has_credentials

    def get_token(self) -> str:
        """Return the token to send with ``set_auth_token``, signing in if needed."""
        if self._token:
            return self._token
        if self.has_credentials:
            self._token = self.sign_in()
            return self._token
        return ANONYMOUS_TOKEN

    def sign_in(self) -> str:
        """Sign in with username/password and return the account's auth token."""
        if not self.has_credentials:
            raise AuthenticationError("Username and password are required to sign in")
        http = self._session or requests.Session()
        try:
            resp = http.post(
                SIGNIN_URL,
                data={"username": self.username, "password": self.password, "remember": "on"},
                headers={"Referer": "https://www.tradingview.com"},
                timeout=15,
            )
            resp.raise_for_status()
            body = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise AuthenticationError(f"TradingView sign-in request failed: {exc}") from exc

        if body.get("error"):
            # Accounts with 2FA or a captcha challenge land here.
            raise AuthenticationError(f"TradingView sign-in refused: {body['error']}")
        token = (body.get("user") or {}).get("auth_token")
        if not token:
            raise AuthenticationError("TradingView sign-in response had no auth_token")
        return token
