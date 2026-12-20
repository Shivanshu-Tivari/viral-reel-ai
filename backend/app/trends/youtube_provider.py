import logging
import httpx
from datetime import datetime, timezone, timedelta
from typing import List
from app.trends.base import TrendProvider
from app.models.trend import TrendItem, TrendPlatform, TrendGrowth
from app.services.db import get_setting

logger = logging.getLogger(__name__)

class YouTubeTrendProvider(TrendProvider):
    @property
    def platform_name(self) -> str:
        return "youtube"

    async def fetch_trends(self, country: str = "US", category: str = "all") -> List[TrendItem]:
        api_key = get_setting("youtube_api_key", "")
        now_str = datetime.now(timezone.utc).isoformat()
        
        if not api_key:
            logger.info("YouTube API key not configured. Returning curated baseline YouTube Shorts trends.")
            return self._get_fallback_trends(now_str, country)

        items: List[TrendItem] = []
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                # 1. Most Popular Videos / Shorts
                params = {
                    "part": "snippet,contentDetails,statistics",
                    "chart": "mostPopular",
                    "regionCode": country,
                    "maxResults": 10,
                    "key": api_key
                }
                resp = await client.get("https://www.googleapis.com/youtube/v3/videos", params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    for v in data.get("items", []):
                        snip = v.get("snippet", {})
                        title = snip.get("title", "")
                        desc = snip.get("description", "")
                        tags = snip.get("tags", [])[:5]
                        hashtags = [f"#{t.replace(' ', '')}" for t in tags] if tags else ["#Shorts", "#Trending", "#ViralShorts"]
                        
                        items.append(TrendItem(
                            id=f"yt_{v.get('id', '')}",
                            platform=TrendPlatform.YOUTUBE,
                            topic=title[:80],
                            category=snip.get("categoryTitle", "Entertainment"),
                            country=country,
                            growth=TrendGrowth.RISING,
                            velocity_score=92,
                            description=f"Trending on YouTube Shorts in {country}. High retention format with quick payoff.",
                            suggested_hashtags=hashtags,
                            suggested_sound_genre="Upbeat Bass / Trend Hook",
                            last_updated=now_str
                        ))
                else:
                    logger.warning(f"YouTube videos.list returned {resp.status_code}: {resp.text}")

                # 2. Search for high-view Shorts published in the last 7 days
                seven_days_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
                search_params = {
                    "part": "snippet",
                    "q": "#shorts",
                    "type": "video",
                    "videoDuration": "short",
                    "publishedAfter": seven_days_ago,
                    "order": "viewCount",
                    "regionCode": country,
                    "maxResults": 5,
                    "key": api_key
                }
                s_resp = await client.get("https://www.googleapis.com/youtube/v3/search", params=search_params)
                if s_resp.status_code == 200:
                    s_data = s_resp.json()
                    for sv in s_data.get("items", []):
                        snip = sv.get("snippet", {})
                        title = snip.get("title", "")
                        vid_id = sv.get("id", {}).get("videoId", "")
                        items.append(TrendItem(
                            id=f"yt_s_{vid_id}",
                            platform=TrendPlatform.YOUTUBE,
                            topic=f"Shorts Viral: {title[:70]}",
                            category="Shorts Top",
                            country=country,
                            growth=TrendGrowth.PEAKING,
                            velocity_score=96,
                            description="Top 7-day view velocity across YouTube Shorts. Rapid curiosity hook.",
                            suggested_hashtags=["#Shorts", "#Viral", "#FYP", "#TrendingNow", "#Subscribe"],
                            suggested_sound_genre="Fast-paced Electronic / Lo-Fi Beat",
                            last_updated=now_str
                        ))

            except Exception as e:
                logger.error(f"Error calling YouTube Data API: {e}")

        if not items:
            return self._get_fallback_trends(now_str, country)
            
        return items

    def _get_fallback_trends(self, now_str: str, country: str) -> List[TrendItem]:
        return [
            TrendItem(
                id="yt_curated_1",
                platform=TrendPlatform.YOUTUBE,
                topic="Before & After Transformation / 'Wait for it' Payoff",
                category="Life Hacks & DIY",
                country=country,
                growth=TrendGrowth.RISING,
                velocity_score=95,
                description="High retention pattern: 2s visual teaser followed by rapid progression and end payoff.",
                suggested_hashtags=["#Shorts", "#Transformation", "#Satisfying", "#WaitTillTheEnd", "#LifeHacks"],
                suggested_sound_genre="Building Suspense Synth",
                last_updated=now_str
            ),
            TrendItem(
                id="yt_curated_2",
                platform=TrendPlatform.YOUTUBE,
                topic="3 Harsh Truths / Unexpected Facts You Didn't Know",
                category="Educational & Mindset",
                country=country,
                growth=TrendGrowth.RISING,
                velocity_score=91,
                description="High completion rate format using rapid 3-part bullet points with punch text-overlay.",
                suggested_hashtags=["#Shorts", "#PsychologyFacts", "#Mindset", "#DidYouKnow", "#DeepThoughts"],
                suggested_sound_genre="Dark Ambient / Phonk Underlay",
                last_updated=now_str
            ),
            TrendItem(
                id="yt_curated_3",
                platform=TrendPlatform.YOUTUBE,
                topic="Split-Screen Satisfying Gameplay Commentary",
                category="Gaming & Commentary",
                country=country,
                growth=TrendGrowth.PEAKING,
                velocity_score=88,
                description="Keeps viewer attention doubled with top speaker and bottom kinetic ASMR video.",
                suggested_hashtags=["#Shorts", "#Gaming", "#Satisfying", "#Storytime", "#Viral"],
                suggested_sound_genre="Chill Hop Beats",
                last_updated=now_str
            )
        ]
