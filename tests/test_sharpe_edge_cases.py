import sys
import numpy as np
import pandas as pd
import unittest
from pathlib import Path

# Add project root to path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.metrics.ratios import compute_sharpe_arithmetic

class TestSharpeEdgeCases(unittest.TestCase):
    def create_mock_result(self, returns_list):
        idx = pd.date_range(start="2020-01-01", periods=len(returns_list), freq="D")
        return pd.DataFrame({
            "strategy_return": returns_list,
            "equity_curve": np.cumsum(returns_list) + 10000,
            "drawdown": 0
        }, index=idx)

    def test_sharpe_insufficient_data(self):
        # Less than 30 points (MIN_DATA_POINTS)
        returns = [0.01] * 10
        df = self.create_mock_result(returns)
        self.assertTrue(np.isnan(compute_sharpe_arithmetic(df)))

    def test_sharpe_std_zero(self):
        # std = 0 (e.g., constant returns or all zeros)
        # Need at least 30 points
        returns = [0.0] * 35
        df = self.create_mock_result(returns)
        self.assertTrue(np.isnan(compute_sharpe_arithmetic(df)))

    def test_sharpe_with_nans(self):
        # Data with NaNs, but enough valid points after dropna
        # 35 valid points
        returns = [0.01] * 20 + [np.nan] * 5 + [0.01] * 15 
        df = self.create_mock_result(returns)
        sharpe = compute_sharpe_arithmetic(df)
        if not np.isnan(sharpe):
             print(f"\nDEBUG: compute_sharpe_arithmetic returned {sharpe} for [0.01]*35")
        self.assertTrue(np.isnan(sharpe))

    def test_sharpe_normal_case(self):
        # Valid normal case
        np.random.seed(42)
        returns = np.random.normal(0.001, 0.02, 35)
        df = self.create_mock_result(returns)
        sharpe = compute_sharpe_arithmetic(df)
        self.assertFalse(np.isnan(sharpe))
        self.assertIsInstance(sharpe, float)

if __name__ == '__main__':
    unittest.main()
