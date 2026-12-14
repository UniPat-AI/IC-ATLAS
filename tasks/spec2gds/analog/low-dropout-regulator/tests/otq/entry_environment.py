"""Retain literal simulation settings from the preserved upstream shell entry."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shlex

VARIABLES = frozenset(('PERF_JOBS', 'PERF_TIMEOUT', 'PERF_SCORE_TIMEOUT'))


def entry_policy(tests):
    entry = (Path(tests) / 'upstream_test.sh').read_bytes()
    values, removed = {}, []
    for line in entry.decode().splitlines():
        words = shlex.split(line, comments=True)
        if not words or words == ['set', '-u']:
            continue
        if words == ['mkdir', '-p', '/logs/verifier', '||', 'exit', '65']:
            break
        if words[0] == 'export' and len(words) > 1:
            for assignment in words[1:]:
                name, separator, value = assignment.partition('=')
                if (name not in VARIABLES or not separator or not re.fullmatch(r'[1-9][0-9]*', value)
                        or name in values or name in removed):
                    raise ValueError('unsupported upstream environment assignment')
                values[name] = value
        elif words[0] == 'unset' and len(words) > 1:
            for name in words[1:]:
                if name not in VARIABLES or name in values or name in removed:
                    raise ValueError('unsupported upstream environment removal')
                removed.append(name)
        else:
            raise ValueError('unsupported upstream verifier preamble')
    else:
        raise ValueError('missing upstream verifier boundary')
    return dict(entry_sha256=hashlib.sha256(entry).hexdigest(), set=values, unset=removed)


@contextmanager
def native_environment(tests):
    policy = entry_policy(tests)
    previous = {key: os.environ.get(key) for key in (*policy['set'], *policy['unset'])}
    try:
        os.environ.update(policy['set'])
        for key in policy['unset']:
            os.environ.pop(key, None)
        yield policy
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
