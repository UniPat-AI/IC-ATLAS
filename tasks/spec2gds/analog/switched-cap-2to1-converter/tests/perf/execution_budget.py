"""Common SC2 complete-chain engineering budgets, independent of score policy.

Preparation is one supervised worker: six Magic invocations and every Python
adapter, native-capacitance check and binding share 7200 s. It is a total cap,
not six independently reservable 900 s slots plus unbounded adapters. The two
to four fresh ngspice refinements and the TT loaded run share 3000 s, as in the
qualified science. The four process-corner workers (ss, ff, sf, fs; each one
light-load and one loaded run) then run concurrently under one separate shared
3000 s deadline, so each corner has the TT allowance. Distinct candidate and
oracle legs run concurrently, so a measured pair needs one leg's worst case.
"""
PREPARATION_SECONDS = 7200
NATIVE_SECONDS = 3000
CORNER_NATIVE_SECONDS = 3000
CORNER_WORKERS = 4
CLEANUP_SECONDS = 5
WORKER_CLEANUPS = 2
FINALIZE_SECONDS = 120
HARNESS_TIMEOUT_SECONDS = (PREPARATION_SECONDS + NATIVE_SECONDS + CORNER_NATIVE_SECONDS
                           + WORKER_CLEANUPS * CLEANUP_SECONDS + FINALIZE_SECONDS)
# The outer harness also owns one bounded descendant-tree cleanup.
PERFORMANCE_SECONDS = HARNESS_TIMEOUT_SECONDS + CLEANUP_SECONDS
MASK_AUDIT_SECONDS = 90 + 120
OUTER_PHYSICAL_SECONDS = 7 * 900 + MASK_AUDIT_SECONDS
PREVIEW_SECONDS = 120 + 5
OUTER_FINALIZE_SECONDS = 240
CONCURRENT_LEGS_SECONDS = PERFORMANCE_SECONDS
MAXIMUM_COMPLETE_CHAIN_SECONDS = (CONCURRENT_LEGS_SECONDS + OUTER_PHYSICAL_SECONDS
                                  + PREVIEW_SECONDS + OUTER_FINALIZE_SECONDS)
VERIFIER_SECONDS = 61200
assert HARNESS_TIMEOUT_SECONDS == 13330
assert PERFORMANCE_SECONDS == 13335
assert MAXIMUM_COMPLETE_CHAIN_SECONDS == 20210
assert VERIFIER_SECONDS > MAXIMUM_COMPLETE_CHAIN_SECONDS
