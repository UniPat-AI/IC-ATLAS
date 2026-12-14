#!/usr/bin/env python3
"""Native full self/mutual C plus independent zero-C wire R, with hard guards.

opamp-high-gbw uses it only for the supply-rail integrity netlist: Magic 8.3.483,
extresist simplify off, and wire R kept only on the declared supply nets
(tb/pex_reduce.txt `ronly`); every other native node is passed to
`extresist ignore`. The scored DUT remains the C-only extract_candidate.py netlist.

The approximation is lumped C at native physical node anchors and a wire-R
network. It is not the old distributed/grounded-coupling extraction recipe.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parent
PUBLISHED_SUFFIXES = ('', '.ext', '.capacitance_audit.json',
                      '.topology_preservation.json', '.physical_ports.json', '.extraction.json', '.interface.json')


def clear_published(output):
    for suffix in PUBLISHED_SUFFIXES:
        Path(str(output) + suffix).unlink(missing_ok=True)


def read_words(path):
    if not path.is_file():
        return []
    return [word for line in path.read_text().splitlines()
            for word in line.split('#', 1)[0].split()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recipe():
    values = {'PEX_NO_RESIST': '', 'PEX_RIGNORE': '', 'PEX_RSKIP': '',
              'PEX_CTHRESH': '0', 'PEX_RTHRESH': '0', 'PEX_RTOL': '10',
              'PEX_RTHRESH2': '', 'PEX_MINRES2': '', 'PEX_R_ONLY_NETS': ''}
    cfg = TOOLS / 'tb/pex_reduce.txt'
    mapping = {'noresist': 'PEX_NO_RESIST', 'xrthresh': 'PEX_RTHRESH2',
               'xrminres': 'PEX_MINRES2', 'ronly': 'PEX_R_ONLY_NETS'}
    if cfg.is_file():
        for raw in cfg.read_text().splitlines():
            line = raw.split('#', 1)[0].strip()
            if not line:
                continue
            if '=' in line:
                key, val = line.split('=', 1)
            else:
                key, val = line.split(None, 1)
                key = mapping.get(key, key)
            if key not in values:
                raise ValueError('Unknown PEX recipe key: ' + key)
            values[key] = val.strip()
    for key in values:
        if key in os.environ:
            values[key] = os.environ[key]
    if values['PEX_NO_RESIST'] not in ('', '0', '1'):
        raise ValueError('PEX_NO_RESIST must be 0 or 1')
    for key in ('PEX_CTHRESH', 'PEX_RTHRESH'):
        if float(values[key]) != 0:
            raise ValueError('Conservative PEX requires ' + key + '=0')
    for key in ('PEX_RTOL', 'PEX_RTHRESH2', 'PEX_MINRES2'):
        if values[key]:
            number = float(values[key])
            if not math.isfinite(number) or number < 0:
                raise ValueError('Invalid numeric PEX option: ' + key)
    return values


def tcl_word(value):
    # Quote a Tcl argument without allowing substitution or brace injection.
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('[', '\\[').replace(']', '\\]').replace('\n', '\\n') + '"'


def run_logged(command, cwd, env, log):
    with log.open('w') as stream:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{Path(command[0]).name} failed with exit {result.returncode}; see {log}')


def guard(script, arguments, directory, report_name):
    command = [sys.executable, str(TOOLS / script), *map(str, arguments)]
    with (directory / report_name).open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{script} rejected extraction; see {directory / report_name}')


def extract(args):
    output = Path(args.out).resolve()
    gds = Path(args.gds).resolve()
    if output == gds:
        raise ValueError('Output must not overwrite the input GDS')
    output.parent.mkdir(parents=True, exist_ok=True)
    clear_published(output)
    cfg = recipe()
    ports = os.environ.get('PEX_PORTS', '').split() or read_words(TOOLS / 'tb/ports.txt')
    if not ports:
        raise ValueError('No declared physical interface ports')
    aliases = os.environ.get('PEX_ALIAS', '').split() or read_words(TOOLS / 'tb/pex_alias.txt')
    if aliases:
        raise ValueError('This conservative recipe requires original physical port names; PEX_ALIAS unsupported')
    binary = Path(os.environ.get('PEX_MAGIC', '/usr/local/bin/magic'))
    if not binary.is_absolute() or not binary.is_file():
        raise ValueError('Pinned Magic binary missing; no PATH fallback')
    version = subprocess.check_output([str(binary), '--version'], text=True).strip()
    if version != args.magic_version:
        raise ValueError(f'Magic version mismatch: expected {args.magic_version}, got {version}')
    pdk = Path(os.environ.get('PDKPATH', '/root/.volare/sky130A'))
    rc = pdk / 'libs.tech/magic/sky130A.magicrc'
    if not gds.is_file() or not rc.is_file():
        raise ValueError('Missing GDS or pinned PDK magicrc')
    directory = Path(tempfile.mkdtemp(prefix=output.name + '.extraction.', dir=output.parent))
    directory.chmod(0o755)
    (Path(str(output) + '.artifact_directory.txt')).write_text(str(directory) + '\n')
    print(f'PEX magic: {version}', flush=True)
    shutil.copyfile(gds, directory / 'layout.gds')
    (directory / 'keep_ports.txt').write_text('\n'.join(ports) + '\n')
    (directory / 'keep_alias.txt').write_text('')
    env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/root', 'LC_ALL': 'C',
           'PDK_ROOT': os.environ.get('PDK_ROOT', '/root/.volare'), 'PDKPATH': str(pdk)}
    flatten = 'gds read layout.gds\nload layout\nflatten layout_f\nload layout_f\nsave layout_f\nquit -noprompt\n'
    (directory / 'flatten.tcl').write_text(flatten)
    run_logged([str(binary), '-dnull', '-noconsole', '-rcfile', str(rc), 'flatten.tcl'], directory, env, directory / 'flatten.log')
    if not (directory / 'layout_f.mag').is_file():
        raise RuntimeError('Magic flatten produced no layout_f.mag')
    guard('normalize_labels.py', [directory / 'layout_f.mag', directory / 'keep_ports.txt', directory / 'keep_alias.txt'], directory, 'labels.log')
    # Check labels on a disposable copy. Any native unique-name correction is
    # an invalid port declaration, not a change to adopt into the C baseline.
    shutil.copyfile(directory / 'layout_f.mag', directory / 'port_check.mag')
    port_tcl = (TOOLS / 'physical_ports.tcl').read_text()
    (directory / 'port_check.tcl').write_text(port_tcl)
    run_logged([str(binary), '-dnull', '-noconsole', '-rcfile', str(rc), 'port_check.tcl'], directory, env, directory / 'port_check.log')
    if 'PHYSICAL_PORT_CHECK_COMPLETED' not in (directory / 'port_check.log').read_text():
        raise RuntimeError('Native physical-port check did not complete')
    guard('verify_physical_ports.py', ['--before', directory / 'port_before.mag',
          '--after', directory / 'port_check.mag', '--ports', directory / 'keep_ports.txt',
          '--queries', directory / 'port_queries.tsv', '--types', directory / 'port_types.tsv',
          '--bare-mag', directory / 'port_bare.mag', '--labeled-ext', directory / 'port_labeled.ext',
          '--bare-ext', directory / 'port_bare.ext', '--output', directory / 'physical_ports.json'],
          directory, 'physical_ports_guard.log')
    noresist = cfg['PEX_NO_RESIST'] == '1'
    lines = [
        'load layout_f', 'select top cell', 'extract no unique',
        'extract no resistance', 'extract do capacitance', 'extract do coupling',
        'feedback clear', 'extract all', 'feedback save initial.feedback.tcl',
        'file copy -force layout_f.ext pre_rc.ext']
    if not noresist:
        lines.extend([
            'set fp [open layout_f.ext r]',
            'while {[gets $fp line] >= 0} {',
            '  if {[lindex $line 0] ni {node substrate}} {continue}',
            '  set name [string trim [lindex $line 1] {"}]',
            '  set x [lindex $line 4]; set y [lindex $line 5]; set t [lindex $line 6]',
            '  if {[lsearch -exact {li p poly ndif pdif ndiff pdiff mvndif mvpdif nw pw dnw m1 m2 m3 m4 m5 met1 met2 met3 met4 met5 metal1 metal2 metal3 metal4 metal5 locali xpc npc pc mcon via via2 via3 via4} $t] < 0} {continue}',
            '  if {[string index $name end] eq "#"} {',
            '    box ${x}i ${y}i [expr {$x + 1}]i [expr {$y + 1}]i',
            '    label $name center $t',
            '  }',
            '  puts "PEX_PHYSICAL_CAP_ANCHOR_ORIGINAL_NAME {$name} $t $x $y"',
            '}', 'close $fp', 'after 1100', 'save layout_f', 'select top cell',
            'extract no resistance', 'extract do capacitance', 'extract do coupling',
            'feedback clear', 'extract all', 'feedback save full_capacitance.feedback.tcl',
            'file copy -force layout_f.ext full_capacitance.ext',
            'extresist tolerance ' + tcl_word(cfg['PEX_RTOL']),
            'extresist simplify ' + args.simplify,
            'extresist mindelay 0'])
        if cfg['PEX_RTHRESH2']:
            lines.append('extresist threshold ' + tcl_word(cfg['PEX_RTHRESH2']))
        if cfg['PEX_MINRES2']:
            lines.append('extresist minres ' + tcl_word(cfg['PEX_MINRES2']))
        only = cfg['PEX_R_ONLY_NETS'].split()
        if only:
            # Keep wire R only on the named supply nets: ignore every other native node.
            lines.extend([
                'set pex_keep_r [list ' + ' '.join(map(tcl_word, only)) + ']', 'set pex_ignored 0',
                'set fp [open full_capacitance.ext r]',
                'while {[gets $fp line] >= 0} {',
                '  if {[lindex $line 0] ni {node substrate}} {continue}',
                '  set name [string trim [lindex $line 1] {"}]',
                '  if {[lsearch -exact $pex_keep_r $name] >= 0} {continue}',
                '  extresist ignore $name', '  incr pex_ignored',
                '}', 'close $fp',
                'puts "PEX_R_ONLY_NETS keep=$pex_keep_r ignored=$pex_ignored"'])
        for node in cfg['PEX_RIGNORE'].split():
            lines.append('extresist ignore ' + tcl_word(node))
        for layer in cfg['PEX_RSKIP'].split():
            lines.append('extresist skip ' + tcl_word(layer))
        lines.extend([
            'puts "PEX_R_POLICY threshold=[extresist threshold] minres=[extresist minres] mindelay=[extresist mindelay]"',
            # Native extract-all automatically produces the wire-R overlay.
            # Configure it first and do not run a second manual extresist pass.
            'extract do resistance', 'extract no capacitance', 'extract no coupling',
            'feedback clear', 'extract all', 'feedback save resistance_only.feedback.tcl',
            'file copy -force layout_f.ext resistance_only.ext'])
        # Magic483 predates the automatic wire-R extraction used by Magic681.
        # Its explicit pass still reads the zero-C extraction, before C restore.
        if args.magic_version == '8.3.483':
            lines.extend(['ext2sim labels on', 'ext2sim', 'extresist all'])
        lines.extend(['file copy -force full_capacitance.ext layout_f.ext',
                      'ext2spice extresist on'])
    else:
        lines.extend(['file copy -force layout_f.ext full_capacitance.ext', 'ext2spice extresist off'])
    lines.extend(['ext2spice cthresh 0', 'ext2spice rthresh 0', 'ext2spice subcircuit top on',
                  'ext2spice -o raw_pex.spice', 'puts "PEX_EXPORT_COMPLETED"', 'quit -noprompt'])
    (directory / 'pex.tcl').write_text('\n'.join(lines) + '\n')
    pex_env = env
    if not noresist:
        # extresist orders its nodes by heap address. Under ASLR the same GDS then extracts
        # differently from run to run, and some orders leave a device terminal on a node
        # that is never declared. A preloaded fixed-address allocator (detalloc.c) makes
        # the wire-R pass, and so every guard verdict on it, the same on every run.
        allocator = directory / 'detalloc.so'
        run_logged(['/usr/bin/gcc', '-O2', '-fno-builtin', '-shared', '-fPIC', '-o', str(allocator),
                    str(TOOLS / 'detalloc.c')], directory, env, directory / 'detalloc_build.log')
        pex_env = dict(env, LD_PRELOAD=str(allocator))
    run_logged([str(binary), '-dnull', '-noconsole', '-rcfile', str(rc), 'pex.tcl'], directory, pex_env, directory / 'pex.log')
    shutil.copyfile(directory / 'pex.log', str(output) + '.pex.log')
    if 'PEX_EXPORT_COMPLETED' not in (directory / 'pex.log').read_text():
        raise RuntimeError('Magic extraction script did not complete')
    guard('validate_pex.py', ['--log', directory / 'pex.log'], directory, 'log_guard.log')
    raw = directory / 'raw_pex.spice'
    if not raw.is_file() or raw.stat().st_size == 0:
        raise RuntimeError('Missing native SPICE output')
    if not noresist:
        if not (directory / 'layout_f.res.ext').is_file():
            raise RuntimeError('Missing native wire-R overlay')
        guard('verify_model_port_partitions.py', [directory, directory / 'topology_preservation.json'], directory, 'topology_guard.log')
    candidate = directory / 'checked_pex.spice'
    candidate.write_text(raw.read_text().replace('**FLOATING', '$ **FLOATING'))
    # Lossless deterministic order before any proof, audit, binding or simulation.
    guard('canonical_flat_pex.py', [candidate, candidate], directory, 'canonical.log')
    # Bind exported representatives to real native physical ports. Magic may
    # legally omit a proven same-net alias; never promote arbitrary RC nodes.
    sys.path.insert(0, str(TOOLS.parent))
    from physical_checks.gate import native_interface_mapping
    interface = native_interface_mapping(directory / 'port_labeled.ext', candidate, ports,
                                          qualification_file=directory / 'physical_ports.json')
    (directory / 'physical_interface.json').write_text(json.dumps(interface, indent=2) + '\n')
    (directory / 'port_guard.log').write_text('Native physical interface mapping PASS\n')
    ground_rows = [shlex.split(row)[1] for row in (directory / 'pre_rc.ext').read_text().splitlines()
                   if row.startswith('substrate ')]
    if len(ground_rows) != 1:
        raise RuntimeError('Cannot determine unique native substrate reference')
    ground = ground_rows[0]
    guard('audit_pex_capacitance.py', ['--ext', directory / 'pre_rc.ext', '--netlist', candidate,
          '--ground', ground, '--output', directory / 'capacitance_audit.json',
          '--require-preserved', '--require-pairs'], directory, 'capacitance_guard.log')
    record = {'recipe': 'release11-native-full-c-wire-r-v1', 'magic_version': version,
              'magic_launcher_sha256': sha(binary), 'gds_sha256': sha(gds),
              'magicrc_sha256': sha(rc), 'mode': 'C-only' if noresist else 'native-lumped-C-plus-wire-R',
              'wire_r_allocator': None if noresist else {'preload': 'detalloc.c', 'source_sha256': sha(TOOLS / 'detalloc.c'),
                                                         'library_sha256': sha(directory / 'detalloc.so')},
              'settings': cfg, 'simplify': args.simplify if not noresist else None,
              'wire_r_only_nets': cfg['PEX_R_ONLY_NETS'].split() if not noresist else None,
              'ground': ground, 'artifact_directory': str(directory),
              'physical_ports_sha256': sha(directory / 'physical_ports.json'),
              'native_geometry_queries_sha256': sha(directory / 'port_queries.tsv'),
              'native_type_alias_queries_sha256': sha(directory / 'port_types.tsv'),
              'raw_pex_sha256': sha(raw), 'validated_pex_sha256': sha(candidate),
              'capacitor_values_rewritten': False, 'positive_resistors_merged_in_postprocessing': False}
    (directory / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    # Publish the final netlist only after every extraction guard has passed.
    shutil.copyfile(candidate, output)
    shutil.copyfile(directory / 'physical_interface.json', str(output) + '.interface.json')
    shutil.copyfile(directory / 'full_capacitance.ext', str(output) + '.ext')
    shutil.copyfile(directory / 'capacitance_audit.json', str(output) + '.capacitance_audit.json')
    shutil.copyfile(directory / 'physical_ports.json', str(output) + '.physical_ports.json')
    if not noresist:
        shutil.copyfile(directory / 'topology_preservation.json', str(output) + '.topology_preservation.json')
    shutil.copyfile(directory / 'receipt.json', str(output) + '.extraction.json')
    print(f'{output}: native capacitance conservation verified; artifacts in {directory}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--magic-version', required=True, choices=['8.3.483', '8.3.681'])
    parser.add_argument('--simplify', choices=['on', 'off'], default='on')
    parser.add_argument('gds', nargs='?', default='/app/layout.gds')
    parser.add_argument('out', nargs='?', default='pex.spice')
    args = parser.parse_args()
    try:
        extract(args)
    except Exception as error:
        print(f'PEX_ERROR: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
        try:
            if Path(args.out).resolve() != Path(args.gds).resolve():
                clear_published(Path(args.out).resolve())
        except OSError as cleanup_error:
            print(f'PEX_ERROR: could not remove invalid output: {cleanup_error}', file=sys.stderr, flush=True)
        return 65
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
