import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from measure.backend_verifier import checkpoint_checks as checks, private_regression as regression
from history_scoring import aggregate_history, evaluation_identity


def policy(testbench_sha="a" * 64):
    return {"version": checks.CHECK_POLICY_VERSION,
            "functional": [{"id": "F_original", "members": ["original"]}, copy.deepcopy(regression.GROUP)],
            "physical": [{"id": "P_original", "members": ["physical"]}],
            "private_regression": {"schema_version": 1, "testbench": "smoke_tb.v",
                                   "sha256": testbench_sha, "timeout_seconds": 3600}}


PASS = "IC_ATLAS_METRIC=pass_count=2\nIC_ATLAS_METRIC=total_count=2\n"


class PrivateRegressionTests(unittest.TestCase):
    def test_valid_and_incomplete_executions(self):
        self.assertTrue(regression.parse(PASS, 0, False, policy())["passed"])
        for text, code, timeout in [(PASS, 1, False), (PASS, 0, True), ("", 0, False),
                                    (PASS.replace("pass_count=2", "pass_count=1"), 0, False)]:
            with self.subTest(text=text, code=code, timeout=timeout):
                self.assertFalse(regression.parse(text, code, timeout, policy())["passed"])

    def test_diagnostics_cannot_be_hidden_by_passing_counts(self):
        for message in ("ERROR bad", "WATCHDOG", "FAIL mismatch", "TIMEOUT", "FATAL", "IC_ATLAS_METRIC=errors=1"):
            with self.subTest(message=message):
                self.assertFalse(regression.parse(PASS + message, 0, False, policy())["passed"])

    def test_malformed_metrics_and_execution_types(self):
        for text in (PASS + "IC_ATLAS_METRIC=pass_count=2", PASS + "IC_ATLAS_METRIC=broken",
                     PASS + "IC_ATLAS_METRIC=errors=nan", PASS.replace("total_count=2", "total_count=inf")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                regression.parse(text, 0, False, policy())
        for code, timeout in ((False, False), (0, 0), (None, False)):
            with self.subTest(code=code, timeout=timeout), self.assertRaises(ValueError):
                regression.parse(PASS, code, timeout, policy())

    def test_exact_zero_failure_summaries(self):
        for digest, summary in ((regression.CHACHA_TB, "Passed/Failed 2/0"),
                                (regression.JPEG_TB, "SMOKE SUMMARY: checks=2 passed=2 failed=0")):
            with self.subTest(digest=digest):
                self.assertTrue(regression.parse(PASS + summary, 0, False, policy(digest))["passed"])
                self.assertFalse(regression.parse(PASS, 0, False, policy(digest))["passed"])
                self.assertFalse(regression.parse(PASS + summary, 0, False, policy())["passed"])
                self.assertFalse(regression.parse(PASS + summary + "\nERROR", 0, False, policy(digest))["passed"])
                with self.assertRaises(ValueError):
                    regression.parse(PASS + summary + "\n" + summary, 0, False, policy(digest))

    def test_fixture_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "smoke_tb.v"
            source.write_bytes(b"original fixture")
            config = policy(hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertEqual(regression.fixture(config, root), source)
            source.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                regression.fixture(config, root)
            source.unlink()
            with self.assertRaises(ValueError):
                regression.fixture(config, root)
            (root / "other").write_bytes(b"original fixture")
            source.symlink_to("other")
            with self.assertRaises(ValueError):
                regression.fixture(config, root)

    def test_policy_membership_and_types(self):
        for mutate in (lambda config: config["functional"].pop(),
                       lambda config: config["functional"].reverse(),
                       lambda config: config["private_regression"].update(timeout_seconds=1),
                       lambda config: config["private_regression"].update(schema_version=True),
                       lambda config: config["private_regression"].update(testbench="../smoke_tb.v"),
                       lambda config: config.pop("private_regression")):
            config = policy()
            mutate(config)
            with self.assertRaises(ValueError):
                regression.configuration(config)
        original = regression.primary_policy(policy())
        self.assertIsNone(regression.configuration(original))
        self.assertEqual(len(original["functional"]), 1)

    def test_raw_receipt_replay_and_tamper(self):
        logs = {"compile.log": b"", "run.log": PASS.encode()}
        command = ["/usr/bin/iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o",
                   "/out/private_regression.vvp", "/out/inputs/6_final.v", "/out/inputs/smoke_tb.v", "/out/inputs/cells.v"]
        def execution(name, argv):
            return {"argv": argv, "returncode": 0, "timed_out": False,
                    "log": name, "log_sha256": hashlib.sha256(logs[name]).hexdigest()}
        receipt = {"compile": execution("compile.log", command),
                   "execution": execution("run.log", ["/usr/bin/vvp", command[5]]),
                   "parsed": regression.parse(PASS, 0, False, policy())}
        def read(name, expected):
            if hashlib.sha256(logs[name]).hexdigest() != expected:
                raise ValueError("changed log")
            return logs[name]
        self.assertTrue(regression.replay(receipt, read, policy())["passed"])
        for mutate in (lambda value: value["parsed"].update(passed=False),
                       lambda value: value["execution"].update(timed_out=True),
                       lambda value: value["execution"].update(log_sha256="a" * 64),
                       lambda value: value["compile"].update(argv=[]),
                       lambda value: value["execution"].update(argv=["vvp", "/other.vvp"]),
                       lambda value: value.pop("execution")):
            changed = copy.deepcopy(receipt)
            mutate(changed)
            with self.assertRaises((ValueError, KeyError)):
                regression.replay(changed, read, policy())

    def test_failure_participates_in_final_and_history_scoring(self):
        config = policy()
        primary = {"groups": [{"id": "F_original", "state": "PASS"}], "complete": True,
                   "metrics": {"total_op_cycles": 100, "op_count": 2}}
        passing = regression.combine(primary, regression.parse(PASS, 0, False, config), config)
        failing = regression.combine(primary, regression.parse(PASS + "FAIL", 0, False, config), config)
        self.assertEqual(passing["metrics"], primary["metrics"])
        self.assertEqual(failing["metrics"], primary["metrics"])
        policy_sha = checks.digest(json.dumps(config, sort_keys=True).encode())
        fixed = {"private_regression_testbench": "a" * 64}
        def point(ordinal, result):
            odb = f"{ordinal:064x}"
            identity = evaluation_identity(odb, policy_sha, fixed)
            report = {"schema_version": 1, "check_policy_version": checks.CHECK_POLICY_VERSION,
                      "check_policy_sha256": policy_sha, "input_odb_sha256": odb,
                      "evaluation_inputs_sha256": identity,
                      "evaluation_inputs": {"schema_version": 1, "input_odb_sha256": odb,
                                            "check_policy_sha256": policy_sha, "fixed_inputs": fixed},
                      "grading_status": "complete", "qualified": all(row["state"] == "PASS" for row in result["groups"]),
                      "functional": result["groups"], "physical": [{"id": "P_original", "state": "PASS"}],
                      "metrics": {"chip_area_um2": 1.0, "effcp_ns": 1.0, "power_mw": 1.0}}
            return {"iter": ordinal, "bucket": 0, "evaluation_id": identity, "input_odb_sha256": odb, "checks": report}
        scoring = {"budget_n": 4, "work_budget_enabled": False, "work_slot_cpu_s": 1,
                   "objective": {"exponents": {"area_um2": -1.0, "effcp_ns": -1.0, "power_mw": -1.0}, "sum_abs_exponents": 3.0},
                   "anchors": {"oracle": {"area_um2": 1.0, "effcp_ns": 1.0, "power_mw": 1.0}}}
        result = aggregate_history(scoring, config, [point(1, passing), point(2, failing)],
                                   point(3, failing), check_policy_sha256=policy_sha)
        self.assertEqual(result["history_functional_passed"], 3)
        self.assertEqual(result["history_functional_required"], 4)
        self.assertFalse(result["final_qualified"])
        self.assertFalse(result["task_passed"])
        self.assertAlmostEqual(result["total_score_raw"], 0.75)


if __name__ == "__main__":
    unittest.main()
