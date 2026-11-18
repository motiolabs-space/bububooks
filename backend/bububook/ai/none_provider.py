"""The `none` provider: BubuBook without AI (rules-based mode)."""

from collections.abc import Sequence

from bububook.ai.base import AICategory, AIError, AIItem, AISuggestion


class NoneProvider:
    name = "none"
    enabled = False

    def categorize(
        self, items: Sequence[AIItem], categories: Sequence[AICategory]
    ) -> list[AISuggestion]:
        return []

    def extract_transactions(self, lines: Sequence[str], year_hint: int | None = None) -> str:
        raise AIError("AI sedang nonaktif.")
