"""Money math. Amounts are integer rupiah and percentages are integer basis points.

Nothing here uses a float: a share is floored and the leftover rupiah go to one fund.

Percentages that are shown: a share of money (`share_bp`) is rounded half up to a basis
point, so two thirds is 66,67% and the parts of a whole add up. The progress of a plan
is the one exception, and it is floored where it is computed (`plans.view_of`,
`mood`): a milestone must never show before it is reached. Nothing rounds a second
time: the frontend prints basis points as they come (`formatPercent`).
"""

from collections.abc import Sequence

TOTAL_BASIS_POINTS = 10_000


def split_amount(amount: int, percents: Sequence[int]) -> list[int]:
    """Split `amount` by basis points. The shares always add up to `amount`.

    Each share is rounded down; the remainder goes to the first entry (PRD F2 rule 1).
    """
    if not percents or sum(percents) != TOTAL_BASIS_POINTS:
        raise ValueError("percents must total 10000 basis points")
    sign = -1 if amount < 0 else 1
    magnitude = abs(amount)
    shares = [magnitude * percent // TOTAL_BASIS_POINTS for percent in percents]
    shares[0] += magnitude - sum(shares)
    return [sign * share for share in shares]


def ceil_div(numerator: int, denominator: int) -> int:
    """Integer division rounded up (for a positive denominator)."""
    return -(-numerator // denominator)


def share_bp(part: int, whole: int) -> int | None:
    """`part` as basis points of `whole`, rounded half up. None when there is no whole.

    Integer math only: 2 of 3 is 6667 (66,67%), not 6666.
    """
    if whole <= 0:
        return None
    return (2 * part * TOTAL_BASIS_POINTS + whole) // (2 * whole)


def format_rupiah(amount: int) -> str:
    """`Rp1.250.000`; a negative amount is `-Rp1.250.000`."""
    text = f"{abs(amount):,}".replace(",", ".")
    return f"-Rp{text}" if amount < 0 else f"Rp{text}"


def format_percent(basis_points: int) -> str:
    """`60%`, `12,5%`, `33,33%`."""
    whole, rest = divmod(basis_points, 100)
    if rest == 0:
        return f"{whole}%"
    return f"{whole},{rest:02d}".rstrip("0") + "%"
