"""Built-in allocation strategy templates (PRD F2). Percentages are basis points.

The default, `tiga_warna_uang`, is the 3 Warna Uang method by Coach Ferra Trisiana,
used exactly as written in the PRD. No explanatory text is attributed to her here.
"""

from dataclasses import dataclass

TOTAL_BASIS_POINTS = 10_000
DEFAULT_TEMPLATE_KEY = "tiga_warna_uang"

# Design palette (docs/DESIGN_NOTES.md).
CORAL = "#da7b70"
BLUE = "#79afc4"
GREEN = "#4b9f70"
GOLD = "#e7b54e"


@dataclass(frozen=True)
class FundTemplate:
    key: str
    name: str
    percent: int
    color: str
    icon: str


@dataclass(frozen=True)
class StrategyTemplate:
    key: str
    name: str
    # In display order. The first fund also receives the rounding remainder.
    funds: tuple[FundTemplate, ...]


def _generic_funds(harian: int, simpanan: int, lain: int) -> tuple[FundTemplate, ...]:
    return (
        FundTemplate("harian", "Harian dan Kewajiban", harian, CORAL, "🏠"),
        FundTemplate("simpanan", "Simpanan dan Investasi", simpanan, BLUE, "📈"),
        FundTemplate("lain", "Dana Lain", lain, GREEN, "🧺"),
    )


STRATEGY_TEMPLATES: dict[str, StrategyTemplate] = {
    template.key: template
    for template in (
        StrategyTemplate(
            key="tiga_warna_uang",
            name="3 Warna Uang",
            funds=(
                # Emas is set aside first.
                FundTemplate("emas", "Uang Emas", 1000, GOLD, "🤲"),
                FundTemplate("merah", "Uang Merah", 6000, CORAL, "🏠"),
                FundTemplate("biru", "Uang Biru", 2000, BLUE, "📈"),
                FundTemplate("hijau", "Uang Hijau", 1000, GREEN, "🛟"),
            ),
        ),
        StrategyTemplate("sederhana", "Sederhana", _generic_funds(6000, 2000, 2000)),
        StrategyTemplate("kejar_tabungan", "Kejar Tabungan", _generic_funds(5000, 4000, 1000)),
        StrategyTemplate("lunasi_utang", "Lunasi Utang", _generic_funds(7000, 1000, 2000)),
    )
}
