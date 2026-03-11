from __future__ import annotations

import asyncio
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

RSS_SOURCES: dict[str, str] = {
    "blockworks": "https://blockworks.co/feed/",
    "investing":  "https://www.investing.com/rss/news.rss",
    "bbc":        "https://feeds.bbci.co.uk/news/business/rss.xml",
    "zerohedge":  "https://cms.zerohedge.com/fullrss2.xml",
}

# Keywords that boost relevancy score (+2 each)
RELEVANCY_KEYWORDS: list[str] = [
    "fed", "fomc", "rates", "yield", "treasury", "inflation", "cpi", "pce",
    "jobs", "payrolls", "recession", "growth", "gdp", "earnings", "guidance",
    "stocks", "equity", "s&p", "spx", "gold", "dollar", "usd", "oil",
    "crypto", "bitcoin", "volatility", "vix", "china", "europe", "geopolit",
    "tariff", "war", "sanction", "central bank", "boj", "ecb", "rba",
]

# Additional headline-level scoring rules (+1 each)
HEADLINE_BONUS_KEYWORDS: dict[str, int] = {
    "market":   1,
    "stocks":   1,
    "equities": 1,
    "crypto":   1,
    "btc":      1,
}


@dataclass
class RssItem:
    source_key: str
    title: str
    link: str
    published: datetime
    summary: str = ""
    relevancy_score: int = 0
    content_hash: str = ""


def _compute_hash(title: str, link: str) -> str:
    raw = f"{title.strip().lower()}|{link.strip().lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _score_item(title: str, summary: str) -> int:
    text = (title + " " + summary).lower()
    score = 0
    for kw in RELEVANCY_KEYWORDS:
        if kw in text:
            score += 2
    title_lower = title.lower()
    for kw, bonus in HEADLINE_BONUS_KEYWORDS.items():
        if kw in title_lower:
            score += bonus
    return score


def _parse_date(entry: Any) -> datetime:
    # Try published_parsed (struct_time) first
    published_parsed = getattr(entry, "published_parsed", None)
    if published_parsed:
        try:
            import calendar
            ts = calendar.timegm(published_parsed)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            pass
    # Try published string
    published_str = getattr(entry, "published", None) or getattr(entry, "updated", None) or ""
    if published_str:
        try:
            return parsedate_to_datetime(published_str).astimezone(timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


async def _fetch_feed(source_key: str, url: str) -> list[RssItem]:
    try:
        import feedparser  # type: ignore
    except ImportError as exc:
        raise RuntimeError("feedparser is required for RSS fetching") from exc

    loop = asyncio.get_event_loop()
    # feedparser.parse is synchronous — run in executor to avoid blocking
    feed = await loop.run_in_executor(None, feedparser.parse, url)

    items: list[RssItem] = []
    entries = getattr(feed, "entries", []) or []
    for entry in entries:
        title = (getattr(entry, "title", None) or "").strip()
        link = (getattr(entry, "link", None) or "").strip()
        if not title or not link:
            continue

        summary_raw = getattr(entry, "summary", None) or getattr(entry, "description", None) or ""
        # Strip HTML tags from summary
        summary = re.sub(r"<[^>]+>", " ", str(summary_raw))
        summary = " ".join(summary.split())

        published = _parse_date(entry)
        content_hash = _compute_hash(title, link)
        score = _score_item(title, summary)

        items.append(
            RssItem(
                source_key=source_key,
                title=title,
                link=link,
                published=published,
                summary=summary,
                relevancy_score=score,
                content_hash=content_hash,
            )
        )

    return items


async def fetch_rss_items(
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    seen_hashes: set[str] | None = None,
    min_score: int = 0,
) -> list[RssItem]:
    """Fetch all RSS sources, filter by window, deduplicate, and score."""
    tasks = [
        _fetch_feed(source_key, url)
        for source_key, url in RSS_SOURCES.items()
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_items: list[RssItem] = []
    seen = set(seen_hashes or set())

    for result in results:
        if isinstance(result, Exception):
            # Log but don't crash — one bad feed shouldn't kill the run
            continue
        for item in result:
            # Time window filter
            if window_start and item.published < window_start:
                continue
            if window_end and item.published > window_end:
                continue
            # Dedup by content hash
            if item.content_hash in seen:
                continue
            seen.add(item.content_hash)
            # Minimum score filter
            if item.relevancy_score < min_score:
                continue
            all_items.append(item)

    # Sort by relevancy descending, then by date descending
    all_items.sort(key=lambda x: (-x.relevancy_score, -x.published.timestamp()))
    return all_items


def rss_items_to_messages(items: list[RssItem]) -> list[dict[str, Any]]:
    """Convert RSS items into a format suitable for injection into the summarizer prompt."""
    result: list[dict[str, Any]] = []
    for item in items:
        result.append({
            "source_key": item.source_key,
            "title": item.title,
            "link": item.link,
            "published": item.published.isoformat(),
            "summary": item.summary[:500] if item.summary else "",
            "relevancy_score": item.relevancy_score,
        })
    return result
