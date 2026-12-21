"""Test to reproduce the rebalance bug from issue #485"""
from unittest.mock import patch
import pandas as pd
from fastapi.testclient import TestClient
from backend.app.main import app

def test_rebalance_small_sales_not_skipped():
    """Rebalance should not skip small sales that add up to significant drift."""
    weights = dict(AAPL=244, MSFT=244, NVDA=244, USDC=244)
    weights['BTC-USD'] = 24
    dates = pd.bdate_range('2026-01-05', periods=40)
    prices = pd.DataFrame({t: range(100, 140) for t in weights}, index=dates)
    
    with (patch('backend.app.main.load_prices', lambda tickers, period: prices[tickers]),
          patch('engine.o1_exchange.fetch_o1_alpha_tokens', return_value={'tokens': []})):
        response = TestClient(app).post('/rebalance', json={'weights': weights, 'portfolio_value': 100000})
    
    response.raise_for_status()
    plan = response.json()
    
    # Get the orders
    orders = [(o['side'], o['ticker'], o['amountUsd']) for o in plan['o1_order_bundle']['orders']]
    print(f"Orders: {orders}")
    
    # Calculate actual holdings after executing orders
    holdings = {ticker: w * 100 for ticker, w in weights.items()}
    for side, ticker, amount in orders:
        if side == 'BUY':
            holdings[ticker] += amount
        else:  # SELL
            holdings[ticker] -= amount
    
    # Verify the orders balance (total should still be 100000)
    assert sum(holdings.values()) == 100000, f"Orders don't balance: {sum(holdings.values())}"
    
    # Calculate actual top weight after executing orders
    actual_top_weight = max(holdings.values()) / 100000
    reported_top_weight = plan['after']['top_weight']
    
    print(f"Actual holdings: {holdings}")
    print(f"Actual top weight: {actual_top_weight}")
    print(f"Reported top weight: {reported_top_weight}")
    print(f"Target weights: {plan['target_weights']}")
    
    # The bug: reported top_weight is 0.24 but actual is 0.244
    # This assertion should fail before the fix
    assert abs(actual_top_weight - reported_top_weight) < 0.001, \
        f"Reported top_weight {reported_top_weight} doesn't match actual {actual_top_weight}"

if __name__ == '__main__':
    test_rebalance_small_sales_not_skipped()
    print("Test passed!")
