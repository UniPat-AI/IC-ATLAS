#!/usr/bin/env python3
"""Native C-only extraction of the submitted GDS with candidate-local C audit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def run(command, directory, log):
    with log.open('w') as stream:
        process = subprocess.run(list(map(str, command)), cwd=directory, stdout=stream, stderr=subprocess.STDOUT)
    if process.returncode:
        raise ValueError('Native extraction/audit exited ' + str(process.returncode) + '; see ' + str(log))


def extract(gds, output):
    config = json.loads((HERE / 'interface.json').read_text())
    magic = Path('/usr/local/bin/magic')
    version = subprocess.check_output([str(magic), '--version'], text=True).strip()
    if version != config['magic_version']:
        raise ValueError('Pinned Magic version differs')
    rc = Path(os.environ.get('PDKPATH', '/root/.volare/sky130A')) / 'libs.tech/magic/sky130A.magicrc'
    output = output.resolve()
    output.unlink(missing_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=output.name + '.extraction.', dir=output.parent))
    shutil.copy2(gds, directory / 'layout.gds')
    sys.path.insert(0, str(HERE.parent))
    from physical_checks.gate import run_physical_checks, native_interface_mapping
    passed, report = run_physical_checks(directory, rc, HERE / 'tb/ports.txt')
    (directory / 'physical_gate.json').write_text(json.dumps({'passed': passed, 'report': report}, indent=2) + '\n')
    if not passed:
        raise ValueError('Candidate fails native physical port/DRC checks before extraction')
    (directory / 'flatten.tcl').write_text('gds read layout.gds\nload layout\nflatten layout_f\nload layout_f\nsave layout_f\nquit -noprompt\n')
    run([magic, '-dnull', '-noconsole', '-rcfile', rc, 'flatten.tcl'], directory, directory / 'flatten.log')
    run([sys.executable, HERE / 'normalize_labels.py', 'layout_f.mag', HERE / 'tb/ports.txt'], directory, directory / 'labels.log')
    (directory / 'pex.tcl').write_text('load layout_f\nselect top cell\nextract no unique\nextract no resistance\nextract do capacitance\nextract do coupling\nextract all\next2spice extresist off\next2spice cthresh 0\next2spice rthresh 0\next2spice subcircuit top on\next2spice -o raw.spice\nquit -noprompt\n')
    run([magic, '-dnull', '-noconsole', '-rcfile', rc, 'pex.tcl'], directory, directory / 'pex.log')
    run([sys.executable, HERE / 'validate_pex.py', '--log', 'pex.log'], directory, directory / 'validate.log')
    raw = directory / 'raw.spice'
    if not raw.is_file() or not raw.stat().st_size:
        raise ValueError('Native extraction produced no candidate circuit')
    candidate = directory / 'candidate.spice'
    candidate.write_text(raw.read_text().replace('**FLOATING', '$ **FLOATING'))
    # Lossless deterministic order before any proof, audit, binding or simulation.
    run([sys.executable, HERE / 'canonical_flat_pex.py', candidate, candidate], directory, directory / 'canonical.log')
    interface = native_interface_mapping(directory / 'port_labeled.ext', candidate, config['physical_ports'],
        qualification_file=directory / 'physical_ports.json')
    (directory / 'candidate.interface.json').write_text(json.dumps(interface, indent=2) + '\n')
    run([sys.executable, HERE / 'validate_pex.py', '--netlist', candidate,
         '--ports', ' '.join(interface['exported_ports'])], directory, directory / 'ports.log')
    grounds = [shlex.split(row)[1] for row in (directory / 'layout_f.ext').read_text().splitlines() if row.startswith('substrate ')]
    if len(grounds) != 1:
        raise ValueError('Candidate has no unique native substrate reference')
    run([sys.executable, HERE / 'audit_pex_capacitance.py', '--ext', directory / 'layout_f.ext', '--netlist', candidate,
         '--ground', grounds[0], '--output', directory / 'capacitance.json', '--require-preserved', '--require-pairs'], directory, directory / 'capacitance.log')
    shutil.copy2(candidate, output)
    shutil.copy2(directory / 'candidate.interface.json', str(output) + '.interface.json')
    record = {'gds_sha256': hashlib.sha256(gds.read_bytes()).hexdigest(), 'mode': 'native-full-C-only',
              'magic_version': version, 'artifact_directory': str(directory), 'physical_ports_checked': True,
              'candidate_native_capacitance_audited': True, 'fixed_target_netlist_used': False,
              'missing_labels_created': False, 'missing_ports_promoted_from_internal_nodes': False}
    Path(str(output) + '.extraction.json').write_text(json.dumps(record, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gds', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not args.gds.is_file() or args.output.resolve() == args.gds.resolve():
        raise ValueError('Missing GDS or overlapping output path')
    extract(args.gds.resolve(), args.output)


if __name__ == '__main__':
    main()
