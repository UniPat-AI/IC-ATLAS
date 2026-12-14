"""Fixed public engineering budgets; scientific analysis limits are unchanged."""

PREPARATION_SECONDS = 3600
# startup, fresh DC/AC, load/no-load, en18, then corner load/no-load ff, sf, fs, ss.
NATIVE_PHASE_SECONDS = (1800, 1800, 1800, 600, 1800, 1800, 1800, 1800)
CLEANUP_SECONDS = 5
FINALIZE_SECONDS = 120
# Finalization includes preparation-worker cleanup and measurement publication.
PERFORMANCE_SECONDS = (PREPARATION_SECONDS + sum(NATIVE_PHASE_SECONDS)
                       + len(NATIVE_PHASE_SECONDS) * CLEANUP_SECONDS
                       + FINALIZE_SECONDS)
