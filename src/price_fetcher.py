from __future__ import annotations

"""
Fetch current prices and % changes for SPX, BTC, GOLD, CRUDE OIL.

Uses Yahoo Finance's unofficial JSON API (no API key required).
Tickers:
  SPX       -> ^GSPC
  BTC       -> BTC-USD
  GOLD      -> GC=F  (Gold Futures)
  CRUDEOIL  -> CL=F  (WTI Crude Oil Futures)
"""

import asyncio
from dataclasses import dataclass
from typing import Any


PRICE_SYMBOLS: dict[str, str] = {
    "SPX":      "^GSPC",
    "BTC":      "BTC-USD",
    "GOLD":     "GC=F",
    "CRUDEOIL": "CL=F",
}

_YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=2d"
_YAHOO_URL_ALT = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=2d"


@dataclass
class PriceData:
    name: str
    price: float
    change_pct: float   # e.g. +1.23 or -0.54
    currency: str = "USD"

    def format(self) -> str:
        sign = "+" if self.change_pct >= 0 else ""
        arrow = "▲" if self.change_pct >= 0 else "▼"
        price_str = f"{self.price:,.2f}" if self.price < 10_000 else f"{self.price:,.0f}"
        return f"{self.name}: {price_str} {arrow} {sign}{self.change_pct:.2f}%"


async def _fetch_yahoo(session: Any, symbol: str, name: str) -> PriceData | None:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }

    for url_template in (_YAHOO_URL, _YAHOO_URL_ALT):
        url = url_template.format(symbol=symbol)
        try:
            async with session.get(url, headers=headers, timeout=10) as resp:
                if resp.status != 200:
                    continue
                data = await resp.json(content_type=None)
                price, change_pct = _parse_yahoo_response(data)
                if price is not None:
                    return PriceData(name=name, price=price, change_pct=change_pct or 0.0)
        except Exception:
            continue

    return None


def _parse_yahoo_response(data: dict[str, Any]) -> tuple[float | None, float | None]:
    try:
        result = data["chart"]["result"][0]
        meta = result["meta"]
        price = float(meta.get("regularMarketPrice") or meta.get("previousClose") or 0)
        prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or 0)
        if price and prev_close:
            change_pct = ((price - prev_close) / prev_close) * 100.0
        else:
            change_pct = 0.0
        if price:
            return price, change_pct
    except Exception:
        pass
    return None, None


async def fetch_prices() -> list[PriceData]:
    """
    Fetch all configured asset prices concurrently.
    Returns a list of PriceData in the order defined in PRICE_SYMBOLS.
    Failed fetches are silently skipped.
    """
    try:
        import aiohttp
    except ImportError as exc:
        raise RuntimeError("aiohttp is required for price fetching") from exc

    async with aiohttp.ClientSession() as session:
        tasks = [
            _fetch_yahoo(session, ticker, name)
            for name, ticker in PRICE_SYMBOLS.items()
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    prices: list[PriceData] = []
    for result in results:
        if isinstance(result, PriceData):
            prices.append(result)
        # Silently skip errors or None
    return prices


def format_price_block(prices: list[PriceData]) -> str:
    """Format prices as a compact header block for a Telegram message."""
    if not prices:
        return ""
    lines = ["Markets:"]
    for p in prices:
        lines.append(f"  {p.format()}")
    return "\n".join(lines)
