# -*- coding: utf-8 -*-
"""Chi so benchmark LFW tren mang nho. Khong tai anh, khong mo mo hinh."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None

from yolohome.face import lfw_metrics


@unittest.skipIf(np is None, "chua cai numpy")
class RatesAndThresholdTest(unittest.TestCase):
    def test_perfect_split_at_the_gap(self):
        scores = [0.9, 0.8, 0.4, 0.2]
        labels = [1, 1, 0, 0]
        row = lfw_metrics.rates_at_threshold(scores, labels, 0.5)
        self.assertEqual((row["tp"], row["fn"], row["fp"], row["tn"]), (2, 0, 0, 2))
        self.assertEqual(row["accuracy"], 1.0)
        self.assertEqual(row["far"], 0.0)
        self.assertEqual(row["frr"], 0.0)
        self.assertEqual(row["tar"], 1.0)

    def test_half_the_pairs_flip_at_065(self):
        scores = [0.9, 0.6, 0.7, 0.3]
        labels = [1, 1, 0, 0]
        row = lfw_metrics.rates_at_threshold(scores, labels, 0.65)
        self.assertEqual((row["tp"], row["fn"], row["fp"], row["tn"]), (1, 1, 1, 1))
        self.assertEqual(row["far"], 0.5)
        self.assertEqual(row["frr"], 0.5)
        self.assertEqual(row["accuracy"], 0.5)

    def test_failure_score_counts_as_a_mismatch(self):
        # Cap that loi phat hien (diem -2) bi tu choi. Cap gia loi van bi tu choi dung.
        scores = [0.9, lfw_metrics.FAIL_SCORE, 0.2, lfw_metrics.FAIL_SCORE]
        labels = [1, 1, 0, 0]
        row = lfw_metrics.rates_at_threshold(scores, labels, 0.7)
        self.assertEqual(row["frr"], 0.5)
        self.assertEqual(row["far"], 0.0)
        self.assertEqual(row["tp"], 1)
        self.assertEqual(row["tn"], 2)

    def test_best_threshold_keeps_the_highest_on_a_tie(self):
        # t = 1.0 va t = 0.0 deu accuracy 2/3. Giu nguong cao hon.
        chosen = lfw_metrics.best_accuracy_threshold([1.0, 0.0, 0.5], [1, 1, 0])
        self.assertEqual(chosen["threshold"], 1.0)
        self.assertAlmostEqual(chosen["accuracy"], 2.0 / 3.0)

    def test_best_threshold_separates_a_clean_gap(self):
        chosen = lfw_metrics.best_accuracy_threshold([0.9, 0.6, 0.5, 0.2], [1, 1, 0, 0])
        self.assertEqual(chosen["threshold"], 0.6)
        self.assertEqual(chosen["accuracy"], 1.0)


@unittest.skipIf(np is None, "chua cai numpy")
class RocTest(unittest.TestCase):
    def test_auc_matches_mann_whitney_with_ties(self):
        scores = [0.5, 0.5, 0.5, 0.0]
        labels = [1, 1, 0, 0]
        auc = lfw_metrics.roc_auc(scores, labels)
        manual = lfw_metrics.auc_mann_whitney(scores, labels)
        self.assertAlmostEqual(auc, 0.75)
        self.assertAlmostEqual(auc, manual)

    def test_perfect_ranking_has_auc_one_and_eer_zero(self):
        scores = [0.9, 0.8, 0.2, 0.1]
        labels = [1, 1, 0, 0]
        self.assertAlmostEqual(lfw_metrics.roc_auc(scores, labels), 1.0)
        eer = lfw_metrics.equal_error_rate(scores, labels)
        self.assertAlmostEqual(eer["eer"], 0.0)

    def test_interleaved_eer_is_one_third(self):
        scores = [0.9, 0.8, 0.7, 0.2, 0.1]
        labels = [1, 1, 0, 0, 1]
        eer = lfw_metrics.equal_error_rate(scores, labels)
        self.assertAlmostEqual(eer["eer"], 1.0 / 3.0, places=6)
        self.assertAlmostEqual(lfw_metrics.roc_auc(scores, labels), 4.0 / 6.0)

    def test_reversed_pair_has_eer_one(self):
        eer = lfw_metrics.equal_error_rate([0.3, 0.7], [1, 0])
        self.assertAlmostEqual(eer["eer"], 1.0)

    def test_tar_at_far_cap_uses_a_real_threshold(self):
        scores = [0.9, 0.4, 0.6, 0.1]
        labels = [1, 1, 0, 0]
        tight = lfw_metrics.tar_at_far_cap(scores, labels, 0.0)
        loose = lfw_metrics.tar_at_far_cap(scores, labels, 0.5)
        self.assertAlmostEqual(tight["tar"], 0.5)
        self.assertEqual(tight["far"], 0.0)
        self.assertAlmostEqual(loose["tar"], 1.0)
        self.assertLessEqual(loose["far"], 0.5)
        # Nguong do chinh la mot diem trong tap, hoac sat tren diem cao nhat.
        row = lfw_metrics.rates_at_threshold(scores, labels, loose["threshold"])
        self.assertAlmostEqual(row["tar"], loose["tar"])
        self.assertLessEqual(row["far"], 0.5 + 1e-12)

    def test_symmetric_scores_have_eer_one_half(self):
        scores = [0.2, 0.4, 0.6, 0.8, 0.2, 0.4, 0.6, 0.8]
        labels = [1, 1, 1, 1, 0, 0, 0, 0]
        eer = lfw_metrics.equal_error_rate(scores, labels)
        self.assertAlmostEqual(eer["eer"], 0.5)
        self.assertAlmostEqual(lfw_metrics.roc_auc(scores, labels), 0.5)


@unittest.skipIf(np is None, "chua cai numpy")
class FoldAndProjectThresholdTest(unittest.TestCase):
    def test_two_folds_do_not_peek_at_the_test_fold(self):
        # Fold 0 tach sach o 0.9. Fold 1 chi dung neu nguong nam trong (0.3, 0.4].
        scores = [0.9, 0.1, 0.4, 0.3]
        labels = [1, 0, 1, 0]
        folds = [0, 0, 1, 1]
        result = lfw_metrics.kfold_verification(scores, labels, folds, n_folds=2)
        by_fold = {row["fold"]: row for row in result["folds"]}
        self.assertEqual(by_fold[0]["threshold"], 0.4)
        self.assertEqual(by_fold[0]["accuracy"], 1.0)
        self.assertEqual(by_fold[1]["threshold"], 0.9)
        self.assertEqual(by_fold[1]["accuracy"], 0.5)
        self.assertAlmostEqual(result["mean"], 0.75)
        # Do lech chuan mau cua (1.0, 0.5): sqrt(0.125).
        self.assertAlmostEqual(result["std_sample"], (0.125 ** 0.5))

    def test_identical_folds_have_zero_std(self):
        scores = []
        labels = []
        folds = []
        for fold in range(10):
            scores.extend((0.8, 0.2))
            labels.extend((1, 0))
            folds.extend((fold, fold))
        result = lfw_metrics.kfold_verification(scores, labels, folds, n_folds=10)
        self.assertEqual(result["mean"], 1.0)
        self.assertEqual(result["std_sample"], 0.0)
        self.assertEqual(len(result["folds"]), 10)

    def test_project_threshold_matches_the_evaluate_examples(self):
        # evaluate.pick_threshold: nguoi la 0.42, margin 0.03 -> 0.450; san 0.363.
        self.assertEqual(lfw_metrics.project_threshold([0.1, 0.2, 0.42], 0.0, 0.03, 0.363), 0.45)
        self.assertEqual(lfw_metrics.project_threshold([0.05], 0.0, 0.03, 0.363), 0.363)

    def test_kfold_project_threshold_fits_only_the_other_folds(self):
        # Fold 0: nguoi la 0.20. Fold 1: nguoi la 0.50. San 0, bien 0 de de thay.
        scores = [0.9, 0.2, 0.9, 0.5]
        labels = [1, 0, 1, 0]
        folds = [0, 0, 1, 1]
        result = lfw_metrics.kfold_project_threshold(
            scores, labels, folds, n_folds=2, far_target=0.0, margin=0.0, floor=0.0)
        by_fold = {row["fold"]: row for row in result["folds"]}
        # Train fold 1 co nguoi la 0.5 -> nguong fold 0 = round(0.5 + 1e-6, 3) = 0.5
        self.assertEqual(by_fold[0]["threshold"], 0.5)
        self.assertEqual(by_fold[0]["far"], 0.0)
        self.assertEqual(by_fold[0]["frr"], 0.0)
        # Train fold 0 co nguoi la 0.2 -> nguong 0.2, fold 1 nguoi la 0.5 bi nhan.
        self.assertEqual(by_fold[1]["threshold"], 0.2)
        self.assertEqual(by_fold[1]["far"], 1.0)


@unittest.skipIf(np is None, "chua cai numpy")
class DistributionAndVotingTest(unittest.TestCase):
    def test_distribution_percentiles(self):
        summary = lfw_metrics.distribution([1.0, 2.0, 3.0, 4.0])
        self.assertEqual(summary["n"], 4)
        self.assertEqual(summary["min"], 1.0)
        self.assertEqual(summary["max"], 4.0)
        self.assertAlmostEqual(summary["mean"], 2.5)
        self.assertAlmostEqual(summary["percentiles"]["50"], 2.5)

    def test_binomial_five_of_seven(self):
        self.assertEqual(lfw_metrics.binomial_at_least(0.0, 5, 7), 0.0)
        self.assertEqual(lfw_metrics.binomial_at_least(1.0, 5, 7), 1.0)
        self.assertAlmostEqual(lfw_metrics.binomial_at_least(0.5, 5, 7), 29.0 / 128.0)
        # p = 0.2: tinh tay C(7,5)+... 
        from math import comb
        p = 0.2
        manual = sum(comb(7, k) * (p ** k) * ((1 - p) ** (7 - k)) for k in range(5, 8))
        self.assertAlmostEqual(lfw_metrics.binomial_at_least(p, 5, 7), manual)

    def test_empty_distribution(self):
        self.assertEqual(lfw_metrics.distribution([]), {"n": 0})


class ParsePairsTest(unittest.TestCase):
    def test_two_folds_build_lfw_paths(self):
        text = "\n".join([
            "2\t1",
            "Ann_Lee\t1\t2",
            "Bob\t3\tCara\t4",
            "Dan\t10\t12",
            "Eve\t5\tFay_Ng\t6",
            "",
        ])
        pairs = lfw_metrics.parse_pairs(text)
        self.assertEqual(len(pairs), 4)
        self.assertEqual(pairs[0]["label"], 1)
        self.assertEqual(pairs[0]["fold"], 0)
        self.assertEqual(pairs[0]["path1"], "Ann_Lee/Ann_Lee_0001.jpg")
        self.assertEqual(pairs[0]["path2"], "Ann_Lee/Ann_Lee_0002.jpg")
        self.assertEqual(pairs[1]["label"], 0)
        self.assertEqual(pairs[1]["path2"], "Cara/Cara_0004.jpg")
        self.assertEqual(pairs[2]["fold"], 1)
        self.assertEqual(pairs[2]["path1"], "Dan/Dan_0010.jpg")
        self.assertEqual(pairs[3]["path2"], "Fay_Ng/Fay_Ng_0006.jpg")

    def test_bad_header_and_short_file_raise(self):
        with self.assertRaises(ValueError):
            lfw_metrics.parse_pairs("10\t300\nAnn\t1\t2\n")
        with self.assertRaises(ValueError):
            lfw_metrics.parse_pairs("hello\n")


if __name__ == "__main__":
    unittest.main()
