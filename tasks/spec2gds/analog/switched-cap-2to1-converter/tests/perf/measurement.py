"""Common candidate/oracle execution policy; no reward or input-mode selector."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from .errors import InvalidPEXError, InvalidPerfError
from .harness import _run as run
from .identity import gds_content_identity
from .science_contract import qualify_oracle


def measure_pair(gds, oracle_gds, perf_dir):
    if not Path(oracle_gds).is_file():
        raise InvalidPerfError("Missing authoritative oracle materialization")
    identity = gds_content_identity(gds, oracle_gds)
    with tempfile.TemporaryDirectory(prefix="sc2-pair-") as work:
        if identity is not None:
            oracle_values, oracle_log = run(oracle_gds, perf_dir, work, tag="bench", candidate_reuse=identity)
            candidate_values, candidate_log = None, ""
        else:
            # Distinct inputs: the two legs are independent (own harness process
            # tree, tagged work files and evidence archive) and run concurrently.
            # Leaving the pool waits for both.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sc2-leg") as legs:
                candidate_leg = legs.submit(run, gds, perf_dir, work, tag="pex")
                oracle_leg = legs.submit(run, oracle_gds, perf_dir, work, tag="bench")
            oracle_values, oracle_log = oracle_leg.result()
            candidate_values, candidate_log = candidate_leg.result()
    qualify_oracle(oracle_values)
    if identity is not None:
        candidate_values = dict(oracle_values)
    return candidate_values, oracle_values, candidate_log, oracle_log, identity
