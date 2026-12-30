import unittest
from scripts.rebalancer import compute_cap30, compute_equal, compute_drop_top

class TestRebalancer(unittest.TestCase):
    def test_compute_equal(self):
        weights = {"A": 40, "B": 30, "C": 15, "D": 15}
        equal = compute_equal(weights)
        self.assertEqual(equal, {"A": 25.0, "B": 25.0, "C": 25.0, "D": 25.0})

    def test_compute_drop_top(self):
        weights = {"NVDA": 40.0, "MSFT": 30.0, "GOOGL": 30.0}
        dropped = compute_drop_top(weights)
        self.assertNotIn("NVDA", dropped)
        self.assertAlmostEqual(sum(dropped.values()), 100.0, places=1)

    def test_compute_cap30(self):
        weights = {"NVDA": 60.0, "MSFT": 40.0}
        capped = compute_cap30(weights)
        for w in capped.values():
            self.assertLessEqual(w, 30.001)

if __name__ == "__main__":
    unittest.main()
