"""
Verification script for issue #663 fix.

This script demonstrates that unmapped tickers no longer get grouped together
as "General Equities" when yfinance fails, and don't trigger false sector 
concentration penalties.
"""
import pandas as pd
from unittest.mock import patch, MagicMock, PropertyMock
from engine.universe import SECTORS, GROUPS, classify_and_register_ticker
from engine.metrics import sector_exposure
from engine.stress import shock_for, SCENARIOS

# Clear any previously cached tickers from the module
# Remove test tickers if they were cached
test_tickers = ["TESTUBER", "TESTUNH", "TESTDDOG", "TESTSNOW"]
for t in test_tickers:
    if t in SECTORS:
        del SECTORS[t]
    if t in GROUPS:
        del GROUPS[t]

print("=" * 80)
print("Testing fix for issue #663: Phantom 'General Equities' grouping")
print("=" * 80)
print()

# Mock yfinance to simulate failure (401 error, no data, etc.)
def mock_yfinance_failure(ticker):
    """Mock yfinance.Ticker that raises an exception (simulating 401 error)"""
    raise Exception("Invalid Crumb - User is unable to access this feature")

# Test 1: Verify each unmapped ticker gets a distinct group when yfinance fails
print("Test 1: Each unmapped ticker should get a distinct placeholder group")
print("        (when yfinance fails)")
print("-" * 80)

with patch('yfinance.Ticker') as mock_ticker:
    mock_ticker.side_effect = mock_yfinance_failure
    
    for ticker in test_tickers:
        sector, group = classify_and_register_ticker(ticker)
        print(f"{ticker:12s} -> sector: {sector:20s} | group: {group}")
        assert group.startswith("Unclassified:"), f"Expected 'Unclassified:{ticker}', got '{group}'"
        assert SECTORS[ticker] == sector
        assert GROUPS[ticker] == group

print("✓ All unmapped tickers have distinct 'Unclassified:TICKER' groups")
print()

# Test 2: Verify sector_exposure() doesn't group them together
print("Test 2: sector_exposure() should not group unclassified tickers together")
print("-" * 80)
weights = pd.Series([0.5, 0.5], index=["TESTUBER", "TESTUNH"])
exposure = sector_exposure(weights)
print(f"Portfolio: TESTUBER 50%, TESTUNH 50%")
print(f"Sector exposure: {exposure.to_dict()}")
print()

# The exposure should be empty (or not contain "General Equities")
assert "General Equities" not in exposure, "ERROR: 'General Equities' should not appear!"
assert exposure.empty or exposure.sum() == 0, "ERROR: Unclassified tickers should not contribute to sector exposure!"
print("✓ Unclassified tickers are excluded from sector exposure calculation")
print()

# Test 3: Verify no false sector concentration penalty
print("Test 3: Portfolio of unclassified tickers should not trigger sector penalty")
print("-" * 80)
from engine.score import risk_score
from engine.metrics import concentration

conc = concentration(weights)
max_sector_exp = float(exposure.max()) if not exposure.empty else 0.0
score, level, hits = risk_score(conc, vol=0.20, mdd=-0.10, pairs=[], sector_max=max_sector_exp)

print(f"Concentration: top_weight={conc['top_weight']:.2f}, effective_assets={conc['effective_assets']:.1f}")
print(f"Max sector exposure: {max_sector_exp:.2f}")
print(f"Risk score: {score} ({level})")
print(f"Reasons: {[why for _, why in hits]}")
print()

# Should NOT have the "More than 50% sits in one sector" reason
sector_reasons = [why for _, why in hits if "sector" in why.lower()]
assert len(sector_reasons) == 0, f"ERROR: Should not have sector concentration penalty, but got: {sector_reasons}"
print("✓ No false sector concentration penalty for unclassified tickers")
print()

# Test 4: Verify shock_for() behavior
print("Test 4: shock_for() should return 0.0 for unclassified tickers (expected)")
print("-" * 80)
broad_selloff = SCENARIOS["Broad selloff"]
for ticker in test_tickers:
    shock = shock_for(ticker, broad_selloff)
    print(f"{ticker:12s} -> Broad selloff shock: {shock:.2f}")
    assert shock == 0.0, "Unclassified tickers should have 0.0 shock (no data)"

print()
print("Note: 0.0 shock is expected for unclassified tickers (no data available).")
print("The key fix is that they don't artificially inflate sector concentration.")
print()

# Test 5: Verify mixed portfolio (classified + unclassified)
print("Test 5: Mixed portfolio with classified and unclassified tickers")
print("-" * 80)
mixed_weights = pd.Series([0.25, 0.25, 0.25, 0.25], index=["AAPL", "JNJ", "TESTUBER", "TESTUNH"])
mixed_exposure = sector_exposure(mixed_weights)
print(f"Portfolio: AAPL 25%, JNJ 25%, TESTUBER 25%, TESTUNH 25%")
print(f"Sector exposure: {mixed_exposure.to_dict()}")
print()

# Should only show classified tickers (AAPL -> Big Tech, JNJ -> Healthcare)
assert "Big Tech" in mixed_exposure, "AAPL should be in Big Tech"
assert "Healthcare & Biotechnology" in mixed_exposure, "JNJ should be in Healthcare"
assert "General Equities" not in mixed_exposure, "Should not have 'General Equities'"
assert mixed_exposure["Big Tech"] == 0.25, "Big Tech exposure should be 25%"
assert mixed_exposure["Healthcare & Biotechnology"] == 0.25, "Healthcare exposure should be 25%"

print("✓ Only classified tickers contribute to sector exposure")
print("✓ Unclassified tickers are properly excluded")
print()

# Test 6: Verify that when yfinance succeeds, proper classification still works
print("Test 6: When yfinance succeeds, proper classification should work")
print("-" * 80)

# Clean up test ticker
test_ticker_success = "TESTSUCCESS"
if test_ticker_success in SECTORS:
    del SECTORS[test_ticker_success]
if test_ticker_success in GROUPS:
    del GROUPS[test_ticker_success]

class MockTicker:
    def __init__(self, ticker):
        self.info = {"sector": "Technology", "industry": "Software - Application"}

with patch('yfinance.Ticker', MockTicker):
    sector, group = classify_and_register_ticker(test_ticker_success)
    print(f"{test_ticker_success:12s} -> sector: {sector:20s} | group: {group}")
    assert sector == "Software - Application", f"Expected 'Software - Application', got '{sector}'"
    assert group == "Big Tech", f"Expected 'Big Tech', got '{group}'"

print("✓ When yfinance succeeds, proper classification works")
print()

# Test 7: Verify that when yfinance returns None sector, we get Unclassified
print("Test 7: When yfinance returns None sector, we get Unclassified group")
print("-" * 80)

test_ticker_none = "TESTNONE"
if test_ticker_none in SECTORS:
    del SECTORS[test_ticker_none]
if test_ticker_none in GROUPS:
    del GROUPS[test_ticker_none]

class MockTickerNone:
    def __init__(self, ticker):
        self.info = {"sector": None, "industry": None}

with patch('yfinance.Ticker', MockTickerNone):
    sector, group = classify_and_register_ticker(test_ticker_none)
    print(f"{test_ticker_none:12s} -> sector: {sector:20s} | group: {group}")
    assert group.startswith("Unclassified:"), f"Expected 'Unclassified:{test_ticker_none}', got '{group}'"

print("✓ When yfinance returns None, we get distinct Unclassified group")
print()

print("=" * 80)
print("All tests passed! Issue #663 is fixed.")
print("=" * 80)
print()
print("Summary of changes:")
print("1. classify_and_register_ticker() now assigns distinct 'Unclassified:TICKER' groups")
print("   instead of shared 'General Equities' for unmapped tickers when yfinance fails")
print("2. sector_exposure() filters out 'Unclassified:*' groups")
print("3. This prevents false sector concentration penalties")
print("4. Unclassified tickers still get 0.0 shock (expected - no data)")
print("5. When yfinance succeeds, proper classification still works correctly")
