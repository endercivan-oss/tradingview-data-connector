"""Authentication module for TradingView API"""

import os
from typing import Optional


class TradingViewAuth:
    """Handle TradingView authentication"""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize authentication.

        Args:
            api_key: API key (if not provided, loads from environment)
        """
        self.api_key = api_key or os.getenv("TRADINGVIEW_API_KEY")

    def is_authenticated(self) -> bool:
        """Check if API key is available"""
        return self.api_key is not None

    def get_headers(self) -> dict:
        """Get authorization headers"""
        if not self.is_authenticated():
            return {}
        return {"Authorization": f"Bearer {self.api_key}"}
