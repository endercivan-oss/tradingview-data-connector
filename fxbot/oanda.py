"""OANDA v20 REST client, practice (demo) accounts only.

Needs two values in ``.env``:
  OANDA_API_TOKEN   personal access token for your practice account
  OANDA_ACCOUNT_ID  e.g. 101-001-1234567-001

Live trading is deliberately not supported: the client only ever talks to the
practice server.
"""

import os
from typing import List, Optional

import pandas as pd
import requests

PRACTICE_URL = "https://api-fxpractice.oanda.com/v3"
GRANULARITY = {"1h": "H1", "4h": "H4", "1d": "D"}


class OandaError(RuntimeError):
    pass


def to_instrument(pair: str) -> str:
    pair = pair.upper().replace("/", "").replace("_", "")
    return f"{pair[:3]}_{pair[3:]}"


def price_decimals(pair: str) -> int:
    return 3 if pair.upper().replace("_", "").endswith("JPY") else 5


class OandaClient:
    def __init__(self, token: Optional[str] = None, account_id: Optional[str] = None,
                 session: Optional[requests.Session] = None, timeout: float = 15):
        self.token = token or os.getenv("OANDA_API_TOKEN")
        self.account_id = account_id or os.getenv("OANDA_ACCOUNT_ID")
        if not self.token:
            raise OandaError("Set OANDA_API_TOKEN in .env (practice account token)")
        self.http = session or requests.Session()
        self.http.headers.update({"Authorization": f"Bearer {self.token}",
                                  "Content-Type": "application/json",
                                  "Accept-Datetime-Format": "RFC3339"})
        self.timeout = timeout
        if not self.account_id:
            accounts = self._request("GET", "/accounts").get("accounts", [])
            if len(accounts) != 1:
                raise OandaError(f"Token has {len(accounts)} accounts; set OANDA_ACCOUNT_ID to choose one")
            self.account_id = accounts[0]["id"]
        if not self.account_id.startswith("101-"):
            # OANDA practice account ids start with 101-; live ones with 001-.
            raise OandaError(f"{self.account_id} doesn't look like a practice account. "
                             "This bot only trades OANDA demo accounts.")

    def _request(self, method: str, path: str, **kw) -> dict:
        resp = self.http.request(method, PRACTICE_URL + path, timeout=self.timeout, **kw)
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            raise OandaError(f"OANDA {resp.status_code}: {body.get('errorMessage') or resp.text[:200]}")
        return body

    # ---------------------------------------------------------------- reads

    def account_summary(self) -> dict:
        return self._request("GET", f"/accounts/{self.account_id}/summary")["account"]

    def open_trades(self) -> List[dict]:
        return self._request("GET", f"/accounts/{self.account_id}/openTrades").get("trades", [])

    def candles(self, pair: str, timeframe: str = "4h", count: int = 500) -> pd.DataFrame:
        """Completed mid-price candles, oldest first. The still-forming candle is dropped."""
        body = self._request("GET", f"/instruments/{to_instrument(pair)}/candles",
                             params={"granularity": GRANULARITY[timeframe], "count": count, "price": "M"})
        rows = [(c["time"], *(float(c["mid"][k]) for k in "ohlc"))
                for c in body.get("candles", []) if c.get("complete")]
        df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.set_index("timestamp")

    # ---------------------------------------------------------------- order

    def market_order(self, pair: str, units: int, stop: float, target: float) -> dict:
        """Market order with stop-loss and take-profit attached. ``units`` < 0 sells.

        Returns the fill transaction. Raises OandaError if OANDA cancels the order.
        """
        if units == 0:
            raise ValueError("units must be non-zero")
        d = price_decimals(pair)
        order = {"order": {
            "type": "MARKET",
            "instrument": to_instrument(pair),
            "units": str(int(units)),
            "timeInForce": "FOK",
            "positionFill": "DEFAULT",
            "stopLossOnFill": {"price": f"{stop:.{d}f}", "timeInForce": "GTC"},
            "takeProfitOnFill": {"price": f"{target:.{d}f}", "timeInForce": "GTC"},
        }}
        body = self._request("POST", f"/accounts/{self.account_id}/orders", json=order)
        if "orderCancelTransaction" in body:
            raise OandaError(f"Order cancelled: {body['orderCancelTransaction'].get('reason')}")
        fill = body.get("orderFillTransaction")
        if not fill:
            raise OandaError(f"Order not filled: {body}")
        return fill

    def set_stop(self, trade_id: str, pair: str, price: float) -> dict:
        """Replace an open trade's stop-loss."""
        d = price_decimals(pair)
        return self._request("PUT", f"/accounts/{self.account_id}/trades/{trade_id}/orders",
                             json={"stopLoss": {"price": f"{price:.{d}f}", "timeInForce": "GTC"}})

    def close_trade(self, trade_id: str) -> dict:
        """Close an open trade at market."""
        body = self._request("PUT", f"/accounts/{self.account_id}/trades/{trade_id}/close", json={"units": "ALL"})
        fill = body.get("orderFillTransaction")
        if not fill:
            raise OandaError(f"Trade not closed: {body}")
        return fill

    def spread(self, pair: str) -> float:
        """Current ask - bid for ``pair``, in price units."""
        body = self._request("GET", f"/accounts/{self.account_id}/pricing",
                             params={"instruments": to_instrument(pair)})
        price = body["prices"][0]
        return float(price["asks"][0]["price"]) - float(price["bids"][0]["price"])
