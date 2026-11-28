"""Money math: integer rupiah, basis points, no floats."""

import pytest

from bububook.services.money import (
    ceil_div,
    format_percent,
    format_rupiah,
    share_bp,
    split_amount,
)

THREE_COLORS = [1000, 6000, 2000, 1000]  # emas first, then merah, biru, hijau


def test_split_of_the_prd_example() -> None:
    assert split_amount(10_000_000, THREE_COLORS) == [1_000_000, 6_000_000, 2_000_000, 1_000_000]


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (10_001, [1001, 6000, 2000, 1000]),
        (999, [102, 599, 199, 99]),
        (1, [1, 0, 0, 0]),
        (3, [2, 1, 0, 0]),
        (0, [0, 0, 0, 0]),
        (12_345_678, [1_234_570, 7_407_406, 2_469_135, 1_234_567]),
    ],
)
def test_each_share_is_floored_and_the_remainder_goes_to_the_first(
    amount: int, expected: list[int]
) -> None:
    shares = split_amount(amount, THREE_COLORS)
    assert shares == expected
    assert sum(shares) == amount


@pytest.mark.parametrize("amount", [1, 7, 99, 100, 101, 33_333, 10**13, 987_654_321_987])
@pytest.mark.parametrize(
    "percents", [[3333, 3333, 3334], [1, 9999], [5000, 4000, 1000], [1250] * 8, [10_000, 0]]
)
def test_shares_always_total_the_amount_and_are_whole_rupiah(
    amount: int, percents: list[int]
) -> None:
    shares = split_amount(amount, percents)
    assert sum(shares) == amount
    assert all(isinstance(share, int) and share >= 0 for share in shares)
    # Only the first fund can get more than its floored share.
    assert shares[1:] == [amount * percent // 10_000 for percent in percents[1:]]


def test_a_negative_amount_is_split_the_same_way_with_the_sign_kept() -> None:
    assert split_amount(-999, THREE_COLORS) == [-102, -599, -199, -99]


@pytest.mark.parametrize("percents", [[], [5000, 4000], [6000, 5000], [10_001]])
def test_percents_must_total_exactly_10000(percents: list[int]) -> None:
    with pytest.raises(ValueError, match="10000"):
        split_amount(1000, percents)


def test_ceil_div_rounds_up() -> None:
    assert ceil_div(10, 3) == 4
    assert ceil_div(9, 3) == 3
    assert ceil_div(1, 12) == 1
    assert ceil_div(0, 5) == 0


def test_share_bp() -> None:
    assert share_bp(1, 3) == 3333
    # E2E round 2, C8: rounded half up, not cut. Rp1.500.000 of Rp2.250.000 is 66,67%.
    assert share_bp(1_500_000, 2_250_000) == 6667
    assert share_bp(1, 8) == 1250
    assert share_bp(1, 16) == 625
    assert share_bp(1, 32) == 313  # 3,125% is half way: up
    assert share_bp(0, 7) == 0
    # The two parts of a whole add up again (39,08% + 60,92%).
    assert (share_bp(962_299, 2_462_499), share_bp(1_500_200, 2_462_499)) == (3908, 6092)
    assert share_bp(5, 5) == 10_000
    assert share_bp(5, 0) is None
    assert share_bp(5, -10) is None


def test_formatting() -> None:
    assert format_rupiah(1_250_000) == "Rp1.250.000"
    assert format_rupiah(0) == "Rp0"
    assert format_rupiah(-5000) == "-Rp5.000"
    assert format_percent(10_000) == "100%"
    assert format_percent(1250) == "12,5%"
    assert format_percent(3333) == "33,33%"
    assert format_percent(9005) == "90,05%"
