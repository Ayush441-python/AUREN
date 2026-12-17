
import pytest
from engine.score import risk_score

def test_empty_metrics_score():
    # If the metrics are empty/zero, what does risk_score return?
    conc = {"top_weight": 0, "effective_assets": 0}
    vol = 0
    mdd = 0
    pairs = []
    sector_max = 0
    
    score, level, hits = risk_score(conc, vol, mdd, pairs, sector_max)
    
    print(f"Score: {score}, Level: {level}, Hits: {hits}")
    # Current behavior: Score 0, Level Low, Hits []
    # But wait, if effective_assets < 4, it should hit a rule!
    
    # rule: (conc["effective_assets"] < 4, 15, f"Behaves like only {conc['effective_assets']:.1f} assets")
    assert score == 15
    assert level == "Low"
    assert len(hits) == 1
