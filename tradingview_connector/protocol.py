"""TradingView WebSocket wire protocol helpers.

TradingView has no official public market-data API. Its web charts talk to
``wss://data.tradingview.com/socket.io/websocket`` using a small framing
format::

    ~m~<length>~m~<payload>

where ``<payload>`` is either a JSON object ``{"m": method, "p": params}`` or a
heartbeat ``~h~<n>`` that the client must echo back. Several frames can arrive
concatenated in a single WebSocket message.

This module holds the pure (network-free) parts of that protocol so they can be
unit tested without a connection.
"""

import json
import random
import re
import string
from typing import Any, Dict, List, Optional, Tuple

_FRAME_RE = re.compile(r"~m~(\d+)~m~")
HEARTBEAT_PREFIX = "~h~"


def generate_session_id(prefix: str, length: int = 12) -> str:
    """Return a random session id such as ``cs_abcdefghijkl``."""
    letters = "".join(random.choice(string.ascii_lowercase) for _ in range(length))
    return f"{prefix}_{letters}"


def frame(payload: str) -> str:
    """Wrap a raw payload in a ``~m~len~m~`` frame."""
    return f"~m~{len(payload)}~m~{payload}"


def encode_message(method: str, params: List[Any]) -> str:
    """Encode a ``{"m": method, "p": params}`` call as a framed string."""
    payload = json.dumps({"m": method, "p": params}, separators=(",", ":"))
    return frame(payload)


def split_frames(raw: str) -> List[str]:
    """Split a raw WebSocket message into its individual frame payloads.

    Lengths in the header count characters of the payload, so slicing by that
    length handles payloads that themselves contain ``~m~``.
    """
    payloads: List[str] = []
    pos = 0
    while pos < len(raw):
        match = _FRAME_RE.match(raw, pos)
        if not match:
            raise ValueError(f"Malformed TradingView frame at offset {pos}: {raw[pos:pos + 40]!r}")
        length = int(match.group(1))
        start = match.end()
        payloads.append(raw[start:start + length])
        pos = start + length
    return payloads


def is_heartbeat(payload: str) -> bool:
    return payload.startswith(HEARTBEAT_PREFIX)


def decode_payload(payload: str) -> Optional[Dict[str, Any]]:
    """Decode a JSON payload; return ``None`` for heartbeats or non-JSON payloads."""
    if is_heartbeat(payload):
        return None
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, dict) else None


def extract_bars(message: Dict[str, Any], series_id: str = "s1") -> List[Tuple[float, ...]]:
    """Pull OHLCV bars out of a ``timescale_update`` or ``du`` message.

    Each bar is ``(unix_ts, open, high, low, close, volume)``; volume is 0.0
    when the instrument has none (e.g. most FX pairs).
    """
    if message.get("m") not in ("timescale_update", "du"):
        return []
    params = message.get("p") or []
    if len(params) < 2 or not isinstance(params[1], dict):
        return []
    series = params[1].get(series_id) or {}
    bars = []
    for entry in series.get("s", []):
        values = entry.get("v") or []
        if len(values) < 5:
            continue
        ts, o, h, l, c = values[:5]
        vol = values[5] if len(values) > 5 else 0.0
        bars.append((float(ts), float(o), float(h), float(l), float(c), float(vol)))
    return bars


def symbol_spec(symbol: str, adjustment: str = "splits", session: str = "regular") -> str:
    """Build the ``=``-prefixed JSON symbol spec used by ``resolve_symbol``."""
    return "=" + json.dumps(
        {"symbol": symbol, "adjustment": adjustment, "session": session},
        separators=(",", ":"),
    )
