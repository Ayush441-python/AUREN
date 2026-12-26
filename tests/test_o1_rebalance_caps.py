"""Property tests for engine.o1_exchange.compute_optimal_rebalance_weights.

The function's own docstring promises two things about the weights it returns:
  * no single asset above 25% (it aims for 0.22-0.24 to stay under the 30% concentration rule)
  * at least 4.5 effective assets, i.e. 1/HHI >= 4.5

Before this test file existed both promises were false for concentrated inputs: the fill loop
clamped each recipient at 0.24 and discarded the overflow, the weights then summed to < 1.0, and
the closing renormalisation scaled the capped assets back up to 0.3333 while filtering the
zero-weight diversifiers out. A 100%-NVDA book came back as {NVDA: 0.3333, USDC: 0.3333,
GLD: 0.3333} with 3.0 effective assets.
"""

import random

import pytest

from engine.o1_exchange import compute_optimal_rebalance_weights


def _effective_assets(weights):
    total = sum(weights.values())
    assert total > 0
    shares = [w / total for w in weights.values()]
    hhi = sum(s * s for s in shares)
    return 1.0 / hhi


def _assert_invariants(weights):
    assert weights, "rebalance must not return an empty book"
    total = sum(weights.values())
    # Published weights must sum to 1.0 so a downstream `weight * portfolio_value` is not short.
    assert total == pytest.approx(1.0, abs=1e-6), weights
    assert all(w > 0 for w in weights.values()), weights
    top = max(weights.values()) / total
    assert top <= 0.2501, f"top weight {top:.4f} violates the 25% promise: {weights}"
    eff = _effective_assets(weights)
    assert eff >= 4.499, f"effective assets {eff:.3f} violates the 4.5 promise: {weights}"


# --- the exact shape reported in the issue -------------------------------------------------------
def test_single_asset_book_is_capped_and_diversified():
    weights = compute_optimal_rebalance_weights({"NVDA": 100})
    _assert_invariants(weights)
    assert weights["NVDA"] <= 0.2501
    assert len(weights) >= 5
    assert weights.get("USDC", 0.0) >= 0.14


def test_single_asset_book_with_a_defensive_holding():
    weights = compute_optimal_rebalance_weights({"NVDA": 100, "GLD": 100})
    _assert_invariants(weights)
    assert weights["NVDA"] <= 0.2501 and weights["GLD"] <= 0.2501


def test_two_asset_concentrated_book():
    weights = compute_optimal_rebalance_weights({"NVDA": 70, "AAPL": 30})
    _assert_invariants(weights)
    assert weights["NVDA"] <= 0.2501


def test_three_asset_book():
    weights = compute_optimal_rebalance_weights({"NVDA": 40, "MSFT": 30, "GOOGL": 30})
    _assert_invariants(weights)


def test_lopsided_book_does_not_degenerate_to_equal_thirds():
    # 1000:1 used to come back as 0.3333/0.3333/0.3333 with 3.0 effective assets. Both holdings are
    # above the cap, so both freeze at the cap, but the book must still be diversified properly.
    weights = compute_optimal_rebalance_weights({"NVDA": 1000, "AAPL": 1})
    _assert_invariants(weights)
    assert set(weights) != {"NVDA", "AAPL"}
    assert weights["NVDA"] == pytest.approx(0.22, abs=1e-3)


def test_crypto_only_book():
    weights = compute_optimal_rebalance_weights({"BTC-USD": 100})
    _assert_invariants(weights)


def test_empty_book_falls_back_to_a_valid_diversified_default():
    weights = compute_optimal_rebalance_weights({})
    _assert_invariants(weights)
    assert weights["USDC"] >= 0.14


def test_zero_and_negative_weights_do_not_raise_or_leak_in():
    # Zero/negative inputs are not holdings; the only reason a ticker appears is the diversifier pool.
    weights = compute_optimal_rebalance_weights({"NVDA": 100, "AAPL": 0, "XOM": -5})
    _assert_invariants(weights)
    assert "XOM" not in weights


def test_already_diversified_book_is_not_distorted():
    book = {"AAPL": 18, "JPM": 18, "XOM": 18, "GLD": 18, "BTC-USD": 14, "USDC": 14}
    weights = compute_optimal_rebalance_weights(book)
    _assert_invariants(weights)
    # Every original holding stays close to its request once it is already inside the cap.
    for ticker, share in book.items():
        assert weights[ticker] == pytest.approx(share / 100.0, abs=0.01), (ticker, weights)


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_random_books_hold_the_documented_guarantees(seed):
    universe = [
        "NVDA", "AAPL", "MSFT", "GOOGL", "JPM", "XOM", "BTC-USD",
        "ETH-USD", "GLD", "USDC", "SOL-USD", "AMZN", "KO", "WMT",
    ]
    rng = random.Random(seed)
    for _ in range(400):
        n = rng.randint(1, 8)
        tickers = rng.sample(universe, n)
        book = {t: rng.choice([1, 5, 10, 33.3, 50, 100, 1000, rng.random() * 500]) for t in tickers}
        _assert_invariants(compute_optimal_rebalance_weights(book))


def test_deterministic_for_the_same_input():
    book = {"NVDA": 55, "ETH-USD": 25, "GLD": 20}
    first = compute_optimal_rebalance_weights(book)
    second = compute_optimal_rebalance_weights(dict(book))
    assert first == second
    # Also independent of insertion order after normalisation.
    shuffled = dict(reversed(list(book.items())))
    assert compute_optimal_rebalance_weights(shuffled) == first
