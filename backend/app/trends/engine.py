import json
import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional
from app.config import settings
from app.models.trend import TrendItem, TrendResponse, TrendPlatform
from app.trends.youtube_provider import YouTubeTrendProvider
from app.trends.google_trends import GoogleTrendsProvider
from app.trends.tiktok_provider import TikTokTrendProvider
from app.trends.reels_inference import InstagramReelsInferenceProvider
from app.services.db import get_connection

logger = logging.getLogger(__name__)

class TrendEngine:
    def __init__(self):
        self.providers = {
            TrendPlatform.YOUTUBE: YouTubeTrendProvider(),
            TrendPlatform.GOOGLE: GoogleTrendsProvider(),
            TrendPlatform.TIKTOK: TikTokTrendProvider(),
            TrendPlatform.INSTAGRAM: InstagramReelsInferenceProvider(),
        }
        self._cached_trends: List[TrendItem] = []
        self._last_refresh: Optional[datetime] = None
        self._source_status: Dict[str, str] = {}

    async def get_all_trends(self, country: str = "US", category: str = "all", platform: Optional[str] = None, force_refresh: bool = False) -> TrendResponse:
        now = datetime.now(timezone.utc)
        cache_duration = timedelta(hours=settings.TREND_REFRESH_INTERVAL_HOURS)

        # Check if refresh is needed
        if force_refresh or not self._last_refresh or (now - self._last_refresh) > cache_duration or not self._cached_trends:
            await self.refresh_trends(country)

        items = self._cached_trends

        # Filter by platform if specified
        if platform and platform != "all":
            items = [t for t in items if t.platform.value.lower() == platform.lower()]

        # Filter by category if specified
        if category and category != "all":
            items = [t for t in items if category.lower() in t.category.lower() or category.lower() in t.topic.lower()]

        last_str = self._last_refresh.isoformat() if self._last_refresh else now.isoformat()
        
        return TrendResponse(
            items=items,
            last_updated=last_str,
            disclaimer="Reels trends are inferred from verified YouTube Shorts, Google Trends and TikTok data. Viral scores indicate estimated potential, never guaranteed view counts.",
            source_status=self._source_status
        )

    async def refresh_trends(self, country: str = "US"):
        logger.info(f"Refreshing Trend Intelligence Engine (country: {country})...")
        all_items: List[TrendItem] = []
        now = datetime.now(timezone.utc)
        now_str = now.isoformat()
        self._source_status = {}

        tasks = []
        platform_keys = []
        for p_key, provider in self.providers.items():
            tasks.append(provider.fetch_trends(country=country))
            platform_keys.append(p_key)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for p_key, res in zip(platform_keys, results):
            if isinstance(res, Exception):
                logger.error(f"Provider {p_key.value} failed: {res}")
                self._source_status[p_key.value] = f"Warning: {str(res)}"
            elif isinstance(res, list):
                all_items.extend(res)
                self._source_status[p_key.value] = f"Active ({len(res)} items loaded)"

        # Sort by velocity_score descending
        all_items.sort(key=lambda x: x.velocity_score, reverse=True)
        self._cached_trends = all_items
        self._last_refresh = now

        # Persist to SQLite cache
        try:
            with get_connection() as conn:
                conn.execute("DELETE FROM trends_cache")
                for item in all_items:
                    conn.execute("""
                        INSERT INTO trends_cache (id, platform, category, country, growth, velocity_score, data_json, last_updated)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        item.id,
                        item.platform.value,
                        item.category,
                        item.country,
                        item.growth.value,
                        item.velocity_score,
                        item.model_dump_json(),
                        now_str
                    ))
                conn.commit()
            logger.info(f"Successfully cached {len(all_items)} trends.")
        except Exception as e:
            logger.warning(f"Failed to write trends to SQLite cache: {e}")

    def get_trend_summary_for_ai(self) -> str:
        """Create a compact summary of active trends to inject into the AI prompt."""
        if not self._cached_trends:
            return "General viral formats: 1-2s curiosity hook, surprising reveal, clear payoff, loopable ending."

        lines = ["CURRENT VIRAL SHORT-FORM TRENDS & PATTERNS:"]
        for idx, t in enumerate(self._cached_trends[:6], 1):
            lines.append(f"{idx}. [{t.platform.value.upper()}] {t.topic} (Category: {t.category}, Growth: {t.growth.value}) - Pattern: {t.description}")
        return "\n".join(lines)

trend_engine = TrendEngine()
