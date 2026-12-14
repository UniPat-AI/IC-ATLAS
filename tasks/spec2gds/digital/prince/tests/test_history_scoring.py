import copy
import unittest

from history_scoring import (
    CHECK_POLICY_VERSION, aggregate_history, digest_json, evaluation_identity,
    admit_stamped_history, objective, point_quality,
)


POLICY = {
    "version": CHECK_POLICY_VERSION,
    "functional": [{"id": f"F{i}", "members": [f"f{i}"]} for i in range(10)],
    "physical": [{"id": f"P{i}", "members": [f"p{i}"]} for i in range(14)],
}
POLICY_SHA = digest_json(POLICY)
FIXED = {"testbench": "a" * 64, "profile": "b" * 64,
         "functional_config": None, "scoring_policy": "c" * 64}
CONFIG = {
    "budget_n": 4, "work_budget_enabled": False, "work_slot_cpu_s": 1,
    "objective": {"exponents": {"area_um2": -1.0, "effcp_ns": -1.0,
                                 "power_mw": -1.0}, "sum_abs_exponents": 3.0},
    "anchors": {"oracle": {"area_um2": 1.0, "effcp_ns": 1.0, "power_mw": 1.0}},
}


def point(index, quality=1.0, pf=10, pp=14, qualified=None, bucket=0):
    odb = f"{index:064x}"
    identity = evaluation_identity(odb, POLICY_SHA, FIXED)
    report = {
        "schema_version": 1, "check_policy_version": CHECK_POLICY_VERSION,
        "check_policy_sha256": POLICY_SHA, "input_odb_sha256": odb,
        "evaluation_inputs_sha256": identity,
        "evaluation_inputs": {"schema_version": 1, "input_odb_sha256": odb,
                              "check_policy_sha256": POLICY_SHA, "fixed_inputs": FIXED},
        "grading_status": "complete",
        "qualified": (pf == 10 and pp == 14) if qualified is None else qualified,
        "metrics": {"chip_area_um2": 1 / quality, "effcp_ns": 1.0, "power_mw": 1.0},
        "functional": [{"id": f"F{i}", "state": "PASS" if i < pf else "FAIL"}
                       for i in range(10)],
        "physical": [{"id": f"P{i}", "state": "PASS" if i < pp else "FAIL"}
                     for i in range(14)],
    }
    return {"iter": index, "bucket": bucket, "evaluation_id": identity,
            "input_odb_sha256": odb, "checks": report}


def missing(index, reason="archive_missing"):
    result = point(index)
    result["checks"] = None
    if reason:
        result["archive_error"] = reason
    return result


def score(history, final=None, config=None, **kwargs):
    return aggregate_history(config or CONFIG, POLICY, history,
                             missing(999, "final_missing") if final is None else final,
                             check_policy_sha256=POLICY_SHA, **kwargs)


class HistoryScoringTests(unittest.TestCase):
    def test_document_example_aggregates_before_product(self):
        points = [point(1, 1.2), point(2, 100, 8, 12),
                  point(3, 1000, 6, 7), point(4, 10000, 8, 9)]
        result = score(points)
        self.assertAlmostEqual(result["history_qualified_score"], 1.2)
        self.assertEqual(result["history_functional_passed"], 32)
        self.assertEqual(result["history_functional_required"], 40)
        self.assertEqual(result["history_physical_passed"], 42)
        self.assertEqual(result["history_physical_required"], 56)
        self.assertAlmostEqual(result["total_score_raw"], 0.72)
        self.assertFalse(result["task_passed"])

    def test_alpha_one_all_history_pass_final_fail_keeps_history(self):
        result = score([point(1, 2)])
        self.assertAlmostEqual(result["total_score_raw"], 2)
        self.assertFalse(result["final_qualified"])
        self.assertFalse(result["task_passed"])
        self.assertEqual(result["failure_multiplier"], 1)

    def test_final_pass_uses_clean_h_all_without_history_ratio_penalty(self):
        result = score([point(1, 1.5), point(2, 100, 0, 0)], point(3, 2))
        self.assertAlmostEqual(result["total_score_raw"], 2)
        self.assertEqual(result["history_functional_pass_ratio"], 0.5)
        self.assertTrue(result["task_passed"])
        self.assertEqual(result["history_functional_required"], 20)

    def test_no_salvage_from_failed_high_quality_history(self):
        result = score([point(1, 100000, 10, 13)])
        self.assertEqual(result["history_qualified_score"], 0)
        self.assertEqual(result["total_score"], 0)
        self.assertEqual(result["history_functional_pass_ratio"], 1)

    def test_empty_history_ratios_are_null_and_final_can_score(self):
        result = score([])
        self.assertEqual(result["total_score"], 0)
        self.assertIsNone(result["history_functional_pass_ratio"])
        self.assertIsNone(result["history_physical_pass_ratio"])
        self.assertAlmostEqual(score([], point(4, 2))["total_score_raw"], 2)

    def test_missing_archive_keeps_denominators(self):
        result = score([point(1, 2), missing(2)])
        self.assertEqual(result["grading_status"], "complete")
        self.assertEqual(result["history_functional_required"], 20)
        self.assertEqual(result["history_physical_required"], 28)
        self.assertAlmostEqual(result["total_score_raw"], 0.5)

    def test_unmeasured_history_cannot_publish_complete_score(self):
        result = score([point(1, 2), missing(2, None)])
        self.assertEqual(result["grading_status"], "grading_error")
        self.assertFalse(result["score_available"])
        self.assertIsNone(result["total_score_raw"])
        self.assertEqual(result["unresolved_history_count"], 1)
        self.assertEqual(result["history_functional_required"], 20)

    def test_duplicate_snapshot_does_not_add_weight(self):
        first = point(1, 2)
        result = score([first, copy.deepcopy(first), point(2, 3, 0, 0)])
        self.assertEqual(result["admitted_history_count"], 3)
        self.assertEqual(result["unique_history_count"], 2)
        self.assertEqual(result["duplicate_count"], 1)
        self.assertAlmostEqual(result["total_score_raw"], 0.5)

    def test_final_failure_type_does_not_change_history_ratios(self):
        history = [point(1, 2), point(2, 100, 8, 12)]
        left = score(history, point(3, 100, 9, 14))
        right = score(history, missing(3))
        self.assertEqual(left["total_score_raw"], right["total_score_raw"])

    def test_original_final_gate_remains_required(self):
        final = point(3, 100)
        final["qualification_gate"] = False
        result = score([point(1, 2), point(2, 100, 0, 0)], final)
        self.assertFalse(result["final_qualified"])
        self.assertFalse(result["task_passed"])
        self.assertEqual(result["total_score_raw"], 0.5)

    def test_functional_credit_is_not_zeroed_by_physical_failure(self):
        result = score([point(1, 1, 10, 0)])
        self.assertEqual(result["history_functional_passed"], 10)
        self.assertEqual(result["history_physical_passed"], 0)

    def test_malformed_or_inconsistent_report_blocks_publication(self):
        changes = [
            lambda r: r["functional"].pop(),
            lambda r: r["physical"].append(r["physical"][0]),
            lambda r: r.update(check_policy_sha256="f" * 64),
            lambda r: r.update(input_odb_sha256="f" * 64),
            lambda r: r.update(evaluation_inputs_sha256="f" * 64),
            lambda r: r.update(grading_status="infrastructure_error"),
            lambda r: r.update(grading_status="requires_functional_recheck"),
            lambda r: r.update(qualified=1),
            lambda r: r["functional"][0].update(state="FAIL"),
            lambda r: r["physical"][0].update(state="UNKNOWN"),
            lambda r: r["physical"][0].update(state="ERROR"),
            lambda r: r["functional"][0].update(id=[]),
        ]
        for change in changes:
            with self.subTest(change=change):
                candidate = point(1, 2)
                change(candidate["checks"])
                result = score([candidate])
                self.assertEqual(result["grading_status"], "grading_error")
                self.assertIsNone(result["total_score_raw"])

    def test_cpu_envelope_holds_best_without_backfill(self):
        cfg = dict(CONFIG, work_budget_enabled=True)
        result = score([point(1, 2, bucket=2)], point(2, 3), config=cfg,
                       total_cpu_ns=3_000_000_000)
        self.assertEqual(result["history_envelope"], [0, 0, 2, 2])
        for actual, expected in zip(result["envelope"], [0, 0, 2, 3]):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(result["total_score_raw"], 1.25)

    def test_final_over_budget_adds_no_quality(self):
        cfg = dict(CONFIG, work_budget_enabled=True)
        result = score([point(1, 2)], point(2, 100), config=cfg,
                       total_cpu_ns=4_000_000_000)
        self.assertEqual(result["total_score_raw"], 2)
        self.assertEqual(result["final_excluded_reason"], "over_budget")

    def test_unknown_clock_and_untrusted_inventory_are_grading_errors(self):
        cfg = dict(CONFIG, work_budget_enabled=True)
        self.assertEqual(score([point(1)], config=cfg)["grading_status"], "grading_error")
        result = score([], admission_errors=["trusted_root_ledger_missing"])
        self.assertEqual(result["grading_status"], "grading_error")

    def test_power_changes_quality_and_invalid_power_never_scores(self):
        exponents, reference = objective(CONFIG)
        metrics = dict(reference, power_mw=0.5)
        self.assertAlmostEqual(point_quality(metrics, exponents, reference), 2)
        for invalid in (None, 0, -1, float("nan"), float("inf"), True):
            with self.subTest(invalid=invalid):
                metrics["power_mw"] = invalid
                self.assertIsNone(point_quality(metrics, exponents, reference))

    def test_average_operation_cycles_remain_a_quality_dimension(self):
        cfg = copy.deepcopy(CONFIG)
        cfg["objective"]["exponents"]["avg_op_cycles"] = -1
        cfg["objective"]["sum_abs_exponents"] = 4
        cfg["anchors"]["oracle"]["avg_op_cycles"] = 20
        exponents, ref = objective(cfg)
        values = dict(CONFIG["anchors"]["oracle"], total_op_cycles=20, op_count=2)
        self.assertAlmostEqual(point_quality(values, exponents, ref), 2)

    def test_bad_reference_sum_alpha_or_inventory_is_rejected(self):
        for invalid in (0, -1, float("nan"), float("inf"), True):
            cfg = copy.deepcopy(CONFIG)
            cfg["anchors"]["oracle"]["power_mw"] = invalid
            with self.assertRaises(ValueError):
                objective(cfg)
        for invalid in (float("nan"), float("inf"), True, 2):
            cfg = copy.deepcopy(CONFIG)
            cfg["objective"]["sum_abs_exponents"] = invalid
            with self.assertRaises(ValueError):
                objective(cfg)
        for alpha in (-1, 1.1, float("nan"), True):
            with self.assertRaises(ValueError):
                score([], failure_alpha=alpha)
        with self.assertRaises(ValueError):
            score([point(1)], admitted_history_count=2)


class HistoricalAdmissionTests(unittest.TestCase):
    def stamp(self, seq, iteration, *, digest=None, cpu=0, path=None):
        return {"seq": seq, "cpu_ns": cpu, "sha256": digest or f"{seq:064x}",
                "path": path or f"/logs/agent/checkpoint_inputs/iter_{iteration:03d}/out/6_final.odb"}

    def admit(self, stamps, config=None, **kwargs):
        return admit_stamped_history(stamps, config or CONFIG,
                                     check_policy_sha256=POLICY_SHA,
                                     fixed_inputs=FIXED, **kwargs)

    def test_root_inventory_does_not_depend_on_agent_jsonl(self):
        result = self.admit([self.stamp(1, 7), self.stamp(2, 2)])
        self.assertEqual([point["iter"] for point in result["history"]], [7, 2])
        self.assertEqual(result["admitted_history_count"], 2)

    def test_duplicate_submissions_consume_seats_before_deduplication(self):
        stamps = [self.stamp(i, i, digest="a" * 64 if i < 3 else None)
                  for i in range(1, 6)]
        result = self.admit(list(reversed(stamps)))
        self.assertEqual([p["iter"] for p in result["history"]], [1, 3, 4])
        self.assertEqual(result["admitted_history_count"], 4)
        self.assertEqual(result["duplicate_count"], 1)
        self.assertEqual(result["excluded"][0]["iter"], 5)
        self.assertEqual(result["excluded"][0]["reason"], "submission_budget_exhausted")

    def test_cpu_filter_follows_submission_budget_and_records_exclusions(self):
        cfg = dict(CONFIG, budget_n=2, work_budget_enabled=True)
        stamps = [self.stamp(1, 0, path="/app/out/6_final.odb"),
                  self.stamp(2, 3, cpu=1_000_000_000),
                  self.stamp(3, 5, cpu=2_000_000_000),
                  self.stamp(4, 7, cpu=3_000_000_000)]
        result = self.admit(stamps, cfg, total_cpu_ns=4_000_000_000)
        self.assertEqual([p["iter"] for p in result["history"]], [3])
        self.assertEqual([p["reason"] for p in result["excluded"]],
                         ["not_a_checkpoint_path", "cpu_work_budget_exhausted",
                          "submission_budget_exhausted"])

    def test_alternate_duplicate_archive_preserves_earliest_position(self):
        cfg = dict(CONFIG, work_budget_enabled=True)
        stamps = [self.stamp(1, 8, digest="a" * 64, cpu=1_000_000_000),
                  self.stamp(2, 9, digest="a" * 64, cpu=2_000_000_000)]
        result = self.admit(stamps, cfg, physical_archive_root="/root/archive",
                            total_cpu_ns=3_000_000_000)
        point = result["history"][0]
        self.assertEqual(point["bucket"], 1)
        self.assertEqual(len(point["archive_candidates"]), 2)
        self.assertEqual(point["archive_candidates"][1]["archive_path"],
                         "/root/archive/iter_009/out/6_final.odb")

    def test_root_clock_and_sequence_failures_are_explicit(self):
        cases = [([self.stamp(True, 0)], "invalid_root_stamp"),
                 ([self.stamp(0, 0)], "invalid_root_stamp"),
                 ([self.stamp(1, 0), self.stamp(1, 1)], "duplicate_root_stamp_sequence"),
                 ([self.stamp(1, 0, cpu=2), self.stamp(2, 1, cpu=1)],
                  "root_cpu_clock_not_monotonic")]
        for stamps, reason in cases:
            with self.subTest(reason=reason):
                result = self.admit(stamps)
                self.assertTrue(any(reason in error for error in result["admission_errors"]))
        cfg = dict(CONFIG, work_budget_enabled=True)
        result = self.admit([self.stamp(1, 0, cpu=10, path="/app/unscored.odb")],
                            cfg, total_cpu_ns=1)
        self.assertIn("work_clock_inconsistent", result["admission_errors"])

    def test_noncanonical_paths_cannot_consume_submission_seats(self):
        for path in ("/logs/agent/checkpoint_inputs/iter_0000/out/6_final.odb",
                     "/logs/agent/checkpoint_inputs/iter_000/../out/6_final.odb",
                     "/logs/agent/checkpoint_inputs/iter_00/out/6_final.odb"):
            with self.subTest(path=path):
                result = self.admit([self.stamp(1, 0, path=path)])
                self.assertEqual(result["history"], [])
                self.assertEqual(result["excluded"][0]["reason"], "not_a_checkpoint_path")


if __name__ == "__main__":
    unittest.main()
