                                                                        
import json
import os
import stat
from pathlib import Path
import subprocess

POLICY = {
    'schema': 'ic-atlas.tool-policy.v1',
    'policy': 'authored-flow-no-bootstrap-v1',
    'bootstrap_allowed': False,
    'image_role': 'agent',
}
FORBIDDEN = (
    '/opt/ic_atlas/orfs_boot',
    '/etc/ic_atlas/orfs_bootstrap.sh',
    '/etc/ic_atlas/orfs_boot_config.mk',
    '/app/orfs_example',
    '/OpenROAD-flow-scripts/flow/Makefile',
    '/OpenROAD-flow-scripts/flow/scripts',
    '/OpenROAD-flow-scripts/flow/settings.mk',
    '/OpenROAD-flow-scripts/flow/designs',
    '/OpenROAD-flow-scripts/tools/AutoTuner',
    '/solution',
)


def main():
    if os.getuid() != 2000:
        raise RuntimeError('check the actual ic_atlas account')
    if json.loads(Path('/etc/ic_atlas/bootstrap_policy.json').read_text()) != POLICY:
        raise RuntimeError('task image has the wrong tool policy')
    present = [name for name in FORBIDDEN if os.path.lexists(name)]
    if present:
        raise RuntimeError('forbidden agent assets: ' + ', '.join(present))
    tests = Path('/tests').lstat()
    if (not stat.S_ISDIR(tests.st_mode) or tests.st_uid != 0 or tests.st_gid != 0
            or stat.S_IMODE(tests.st_mode) != 0o700
            or os.access('/tests', os.R_OK | os.W_OK | os.X_OK)):
        raise RuntimeError('hidden-test directory is not isolated')
    for name in ('/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad',
                 '/OpenROAD-flow-scripts/tools/install/yosys/bin/yosys',
                 '/app/pdk/setup.tcl', '/etc/ic_atlas/measure.sdc'):
        if not os.access(name, os.R_OK):
            raise RuntimeError('required tool or PDK missing: ' + name)
    result = subprocess.run(['/usr/local/bin/ic_atlas_checkpoint', '--bootstrap'],
                            capture_output=True, text=True, timeout=5)
    if result.returncode != 6 or 'bootstrap is disabled' not in result.stderr:
        raise RuntimeError('checkpoint command did not refuse bootstrap')
    print(json.dumps(dict(POLICY, checked_uid=os.getuid(), passed=True)))


if __name__ == '__main__':
    main()
