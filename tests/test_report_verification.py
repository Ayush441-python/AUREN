import unittest

from engine.report import unverified_numbers


class TestUnverifiedNumbersPrecisionTolerance(unittest.TestCase):
    def setUp(self):
        self.metrics = {
            "score": 15,
            "concentration": {
                "top_weight": 0.25,
                "hhi": 0.25,
                "effective_assets": 4.0,
            },
            "volatility": 0.284,
            "max_drawdown": -0.214,
            "correlated_pairs": [("NVDA", "MSFT", 0.45)],
        }

    def test_accepts_legitimate_rounding_at_each_decimal_precision(self):
        report = (
            "Volatility is 28% (28.4%), max drawdown is -21% (-21.4%), "
            "HHI is 0.25 (0.250), correlation is 0.45, and effective assets is 4.0."
        )
        self.assertEqual(unverified_numbers(report, self.metrics), [])

    def test_catches_fabricated_unit_interval_decimals(self):
        report = (
            "HHI is 0.76, pairwise correlation is 0.96, "
            "annualized volatility is 0.79, and effective assets is 3.5."
        )
        flagged = unverified_numbers(report, self.metrics)
        self.assertEqual(flagged, [0.76, 0.96, 0.79, 3.5])

    def test_catches_fabricated_tenth_percent_values(self):
        report = "Annualized volatility is 28.9% and drawdown is -21.9%."
        flagged = unverified_numbers(report, self.metrics)
        self.assertEqual(flagged, [28.9, 21.9])


if __name__ == "__main__":
    unittest.main()
