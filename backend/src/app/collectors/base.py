from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CollectedPost:
    source: str  # "reddit", "x", "hn"
    source_id: str  # unique ID from source platform
    community: str  # community name (subreddit, HN section, V2EX node, etc.)
    title: str
    content: str
    top_comments: list[dict]  # [{author, body, score}]
    url: str
    score: int
    num_comments: int
    author: str
    posted_at: float  # unix timestamp
    language: str = "en"  # content language: "en", "zh", etc.
    metadata_extra: dict | None = None  # platform-specific enrichment data


class BaseCollector(ABC):
    @abstractmethod
    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts from a source. source_config contains identifier, hot_limit, new_limit, etc."""
        ...
