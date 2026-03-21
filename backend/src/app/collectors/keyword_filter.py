class KeywordFilter:
    def __init__(self, positive: list[str], negative: list[str]):
        self.positive = [kw.lower() for kw in positive]
        self.negative = [kw.lower() for kw in negative]

    def should_keep(self, text: str, *, require_positive: bool = False) -> bool:
        """Filter posts by keyword matching.

        Always rejects posts matching negative keywords.
        When require_positive=True, also requires at least one positive keyword match.
        """
        text_lower = text.lower()
        for kw in self.negative:
            if kw in text_lower:
                return False
        if require_positive:
            return any(kw in text_lower for kw in self.positive)
        return True

    def has_positive_signal(self, text: str) -> bool:
        """Check if text matches positive keywords (for scoring, not filtering)."""
        text_lower = text.lower()
        for kw in self.positive:
            if kw in text_lower:
                return True
        return False
