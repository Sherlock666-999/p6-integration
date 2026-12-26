import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]

from run import history_slice, matured_before, state_matrix
from strategy import strict_penetrates


class AlphaContractTests(unittest.TestCase):
    def test_feature_window_excludes_target_and_future(self):
        source = list(range(20))
        window = history_slice(10, 4)
        before = source[window]
        source[10:] = [999] * 10
        self.assertEqual(window.stop, 10)
        self.assertEqual(before, source[history_slice(10, 4)])

    def test_matured_label_has_ten_session_purge(self):
        self.assertTrue(matured_before(85, 5, 100, 10))
        self.assertFalse(matured_before(86, 5, 100, 10))

    def test_equal_low_is_not_strict_penetration(self):
        self.assertFalse(bool(strict_penetrates(100.0, 100.0)))
        self.assertTrue(bool(strict_penetrates(99.5, 100.0)))

    def test_state_cutoffs_are_training_only(self):
        train = [[0.0] * 46 for _ in range(8)]
        for i, v in enumerate(range(1, 9)):
            train[i][15] = v
        test = [[0.0] * 46, [0.0] * 46]
        test[0][15] = 5
        test[1][15] = 100000
        _, first = state_matrix(train, [test[0]])
        _, extended = state_matrix(train, test)
        self.assertEqual(first[0, -5:].tolist(), extended[0, -5:].tolist())
        self.assertEqual(extended[1, -5].item(), 1.0)


if __name__ == "__main__":
    unittest.main()
