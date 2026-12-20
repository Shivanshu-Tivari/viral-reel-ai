from abc import ABC, abstractmethod
from typing import List
from app.models.trend import TrendItem

class TrendProvider(ABC):
    @property
    @abstractmethod
    def platform_name(self) -> str:
        """Name of the platform, e.g. youtube, tiktok, google."""
        pass

    @abstractmethod
    async def fetch_trends(self, country: str = "US", category: str = "all") -> List[TrendItem]:
        """Fetch current trending items. Must return a list of TrendItem models."""
        pass
