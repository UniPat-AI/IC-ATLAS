"""Pure protocol, identity, and archived-artifact regressions; no EDA tools."""

import copy
import difflib
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from backend_verifier import checkpoint_checks as c

HERE = Path(__file__).resolve().parent


class FunctionalProtocolTests(unittest.TestCase):
    def setUp(self):
        self.policy = c.load_policy(HERE / "grading_checks.json")
        primary = c.private_regression.primary_policy(self.policy)
        self.keys = [(g["id"], member) for g in primary["functional"] for member in g["members"]]

    def log(self, failed=()):
        lines = [c.FUNCTIONAL_PREFIX + json.dumps({"group_id": group, "check_id": member,
                  "passed": index not in failed}) for index, (group, member) in enumerate(self.keys)]
        count, passed = len(lines), len(lines) - len(failed)
        lines += [c.SUITE_PREFIX + json.dumps({"schema_version": 1, "check_count": count, "passed_count": passed}),
                  "IC_ATLAS_METRIC=pass_count=" + str(passed), "IC_ATLAS_METRIC=total_count=" + str(count),
                  "IC_ATLAS_METRIC=total_op_cycles=1600", "IC_ATLAS_METRIC=op_count=8"]
        return "\n".join(lines)

    def assertNoCredit(self, text, rc=0, **kwargs):
        result = c.parse_functional(text, rc, self.policy, **kwargs)
        self.assertFalse(result["complete"])
        self.assertFalse(any(row["state"] == "PASS" for row in result["groups"]))

    def test_complete_suite(self):
        result = c.parse_functional(self.log(), 0, self.policy)
        self.assertTrue(result["complete"])
        self.assertEqual(13, sum(row["state"] == "PASS" for row in result["groups"]))
        self.assertEqual(200, result["metrics"]["avg_op_cycles"])

    def test_complete_failure_keeps_other_groups(self):
        result = c.parse_functional(self.log((0,)), 0, self.policy)
        self.assertTrue(result["complete"])
        self.assertEqual(12, sum(row["state"] == "PASS" for row in result["groups"]))

    def test_missing_member(self):
        self.assertNoCredit("\n".join(self.log().splitlines()[1:]))

    def test_watchdog_counts_without_normal_end(self):
        self.assertNoCredit("\n".join(line for line in self.log().splitlines() if not line.startswith(c.SUITE_PREFIX)))

    def test_killed_after_terminal(self):
        self.assertNoCredit(self.log(), -9)
        self.assertNoCredit(self.log(), timed_out=True)

    def test_duplicate_check_and_terminal(self):
        lines = self.log().splitlines()
        self.assertNoCredit(lines[0] + "\n" + self.log())
        self.assertNoCredit(self.log() + "\n" + lines[len(self.keys)])

    def test_check_after_terminal(self):
        self.assertNoCredit(self.log() + "\n" + self.log().splitlines()[0])

    def test_unknown_member(self):
        self.assertNoCredit(self.log().replace("A_reset_state:0", "foreign_assertion", 1))

    def test_terminal_and_original_counts_must_match(self):
        count = len(self.keys)
        log = self.log()
        for pattern in ('"check_count": {}', "pass_count={}"):
            self.assertIn(pattern.format(count), log)
            self.assertNoCredit(log.replace(pattern.format(count), pattern.format(count - 1), 1))

    def test_duplicate_json_or_untyped_boolean(self):
        self.assertNoCredit(self.log().replace('"passed": true', '"passed": true, "passed": false', 1))
        self.assertNoCredit(self.log().replace('"passed": true', '"passed": 1', 1))

    def test_old_log_requires_recheck(self):
        result = c.parse_functional("IC_ATLAS_METRIC=pass_count=10\nIC_ATLAS_METRIC=total_count=10", 0, self.policy)
        self.assertTrue(result["requires_functional_recheck"])

    def test_current_crash_without_events_is_not_legacy(self):
        result = c.parse_functional("", -9, self.policy, legacy=False)
        self.assertFalse(result["requires_functional_recheck"])
        self.assertFalse(any(row["state"] == "PASS" for row in result["groups"]))

    def test_explicit_normal_failure_exit(self):
        self.policy["functional_exit_codes"] = [0, 1]
        self.assertTrue(c.parse_functional(self.log((0,)), 1, self.policy)["complete"])
        self.assertNoCredit(self.log(), 1)


class IdentityTests(unittest.TestCase):
    def fixed(self):
        keys = set(c.FIXED_KEYS) | {"resource." + k for k in c.RESOURCE_KEYS} | {
            "tool." + k for k in ("openroad", "klayout", "bash", "iverilog", "vvp")} | {"liberty.tt"}
        result = {k: "1" * 64 for k in keys}
        result.update(functional_config=None, benchmark_hex=None)
        return result

    def test_canonical_key_order_and_semantic_change(self):
        fixed = self.fixed()
        original = c.evaluation_identity("2" * 64, "3" * 64, fixed)
        self.assertEqual(original, c.evaluation_identity("2" * 64, "3" * 64, dict(reversed(list(fixed.items())))))
        for role in fixed:
            changed = dict(fixed, **{role: "4" * 64})
            self.assertNotEqual(original, c.evaluation_identity("2" * 64, "3" * 64, changed))

    def test_missing_library_or_tool_is_not_an_identity(self):
        for role in ("resource.cell_lef", "tool.vvp", "scoring_policy", "liberty.tt"):
            fixed = self.fixed()
            del fixed[role]
            with self.assertRaises(c.EvidenceError):
                c.evaluation_identity("2" * 64, "3" * 64, fixed)

    def test_compressed_archive_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "backend_final"
            run.mkdir()
            result_raw = b'{"schema_version":1,"inputs":[]}'
            data = b"trusted artifact bytes\n"
            stored = gzip.compress(data, mtime=0)
            (run / "result.json").write_bytes(result_raw)
            (run / "member.gz").write_bytes(stored)
            records = [{"path": "result.json", "stored_as": "result.json", "compression": "none",
                        "bytes": len(result_raw), "stored_bytes": len(result_raw),
                        "sha256": c.digest(result_raw), "stored_sha256": c.digest(result_raw)},
                       {"path": "member", "stored_as": "member.gz", "compression": "gzip",
                        "bytes": len(data), "stored_bytes": len(stored),
                        "sha256": c.digest(data), "stored_sha256": c.digest(stored)}]
            manifest = {"schema": "ic_atlas-backend-archive/1", "runs": [{"name": "backend_final",
                        "source_dir": "/old/remote/backend_final", "capture_complete": True,
                        "files": records, "errors": [], "skipped": []}]}
            path = root / "MANIFEST.json"
            path.write_text(json.dumps(manifest))
            def reader():
                return c.EvidenceReader(run / "result.json", c.digest(result_raw), archive_manifest=path,
                                        expected_archive_manifest_sha256=c.file_sha256(path))
            self.assertEqual(data, reader().read("/old/remote/backend_final/member"))
            (run / "member.gz").write_bytes(stored + b"tampered")
            with self.assertRaises(c.EvidenceError):
                reader().read("member")
            manifest["runs"][0]["files"].append(copy.deepcopy(records[0]))
            path.write_text(json.dumps(manifest))
            with self.assertRaises(c.EvidenceError):
                reader()

    def test_artifacts_cannot_escape(self):
        for path in ("../member", "/abs/member", "member/../../escape"):
            with self.assertRaises(c.EvidenceError):
                c.EvidenceReader.safe_relative(path)


if __name__ == "__main__":
    unittest.main()
