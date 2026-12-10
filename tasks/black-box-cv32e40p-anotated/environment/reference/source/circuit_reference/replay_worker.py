"""Public event replay on the private cached cell model; no cases or gold here."""
import signal
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netlist_sim import execute_files, load_profile, parse_stimulus


def main():
    if len(sys.argv) != 3:
        print("usage: replay_worker.py MODEL_JSON STIMULUS_FILE", file=sys.stderr)
        return 2
    def interrupted(signum, frame):
        # Let execute() finish its exact owned-group cleanup on disconnect.
        raise RuntimeError("reference replay interrupted")
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        profile = load_profile(sys.argv[1])
    except (OSError, ValueError, KeyError, TypeError):
        print("invalid reference configuration or event stimulus", file=sys.stderr)
        return 2
    try:
        with Path(sys.argv[2]).open("rb") as stream:
            events = parse_stimulus(stream, profile["interface"])
            with execute_files(profile, events) as output:
                with output.open("rb") as samples:
                    shutil.copyfileobj(samples, sys.stdout.buffer, 65536)
        sys.stdout.buffer.flush()
        return 0
    except (OSError, ValueError, RuntimeError):
        print("reference simulation failed", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
