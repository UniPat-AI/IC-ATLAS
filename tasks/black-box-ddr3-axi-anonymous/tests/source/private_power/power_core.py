#!/usr/bin/env python3
"""Trusted mapped-netlist power measurement; no synthesis, candidate config, or scoring.

Only native OpenSTA VCD annotation is supported. Old OpenSTA versions fail closed.
Every connected mapped pin must have known, own-netlist waveform activity.
The physical pin inventory holds the pins of leaf (standard-cell) instances only.
Boundary pins of hierarchical instances are not physical pins: OpenSTA neither
annotates nor consumes activity on them. They are inventoried separately and
reported; leaf pins inside any hierarchy level remain fully required.
"""
import argparse
import itertools
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import subprocess


class Unavailable(Exception):
    pass


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def tq(value):
    # Tcl literal list word: prevent interpolation including escaped mapped names.
    return '"' + ''.join('\\' + c if c in '\\"$[]' else c for c in str(value)) + '"'


def run(sta, script, work, stem, timeout):
    script_path = work / (stem + '.tcl')
    script_path.write_text(script)
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
    def limits():
        resource.setrlimit(resource.RLIMIT_AS, (4096 * 1048576,) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if hasattr(os, 'sched_setaffinity'):
            os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    with (work / (stem + '.log')).open('wb') as log:
        p = subprocess.Popen([str(sta), '-exit', str(script_path)], cwd=work, stdout=log, stderr=subprocess.STDOUT, env=env, preexec_fn=limits, start_new_session=True)
        try:
            code = p.wait(timeout=timeout)
        except BaseException:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            raise
    text = (work / (stem + '.log')).read_text(errors='replace')
    if code or re.search(r'(^|\n)(Error:|POWER_ERROR:)', text):
        raise Unavailable(f'OpenSTA failed; see {stem}.log')
    return text


def sta_header(config, netlist):
    c = config['constraints']
    relation = c.get('clock_relation', 'single_clock')
    if relation not in ('single_clock', 'explicit_same_frequency'):
        raise Unavailable('unsupported clock_relation: ' + str(relation))
    if len(c['clocks']) > 1 and relation != 'explicit_same_frequency':
        raise Unavailable('multiple clocks require trusted explicit_same_frequency clock_relation')
    if relation == 'explicit_same_frequency' and len({clock['period_ns'] for clock in c['clocks']}) > 1:
        raise Unavailable('explicit_same_frequency clocks must have identical periods')
    lines = [f'read_liberty {tq(config["liberty"]["path"])}', f'read_verilog {tq(netlist)}', f'link_design {tq(config["top"])}', 'set_cmd_units -time ns -capacitance pF']
    for clock in c['clocks']:
        if clock.get('generated'):
            raise Unavailable('generated clocks need a trusted explicit timing adapter')
        waveform=''
        if 'waveform_ns' in clock:
            rise,fall=clock['waveform_ns'];period=clock['period_ns']
            if not (0 <= rise < period and 0 <= fall <= period) or (fall-rise) % period == 0:
                raise Unavailable('explicit clock rise/fall must be distinct phases within one period')
            if fall <= rise:fall += period
            waveform=f' -waveform {{{rise} {fall}}}'
        lines += [f'create_clock -name {tq(clock["name"])} -period {clock["period_ns"]}{waveform} [get_ports {tq(clock["port"])}]', f'set_clock_transition {c["clock_transition_ns"]} [get_clocks {tq(clock["name"])}]']
    roots = {clock['name']: clock for clock in c['clocks']}
    names = set(roots)
    for clock in c.get('generated_clocks', []):
        if (set(clock) != {'name', 'source_clock', 'target', 'divide_by'}
                or clock['source_clock'] not in roots or clock['name'] in names
                or clock['divide_by'] != 1 or type(clock['divide_by']) is not int
                or clock['target'].get('kind') != 'public_clock_port'):
            raise Unavailable('unsupported explicit output-clock timing relation')
        source = roots[clock['source_clock']]['port']
        target = clock['target']['name']
        lines += [f'set source [get_ports -quiet -regexp {tq("^" + re.escape(source) + "$")}]',
                  f'set target [get_ports -quiet -regexp {tq("^" + re.escape(target) + "$")}]',
                  'if {[llength $source] != 1 || [llength $target] != 1} {error "explicit output clock port missing or ambiguous"}',
                  f'create_generated_clock -name {tq(clock["name"])} -master_clock {tq(clock["source_clock"])} -source $source -divide_by 1 $target',
                  f'set_clock_transition {c["clock_transition_ns"]} [get_clocks {tq(clock["name"])}]']
        names.add(clock['name'])
    if c.get('gating_policy') == 'propagate_characterized_cells':
        lines += ['set_propagated_clock [all_clocks]']
    elif c.get('gating_policy') is not None:
        raise Unavailable('unsupported power clock-propagation timing policy')
    io_clock = c.get('default_io_clock', '__power_io')
    if io_clock == '__power_io':
        lines += [f'create_clock -name __power_io -period {c["io_period_ns"]}']
    elif io_clock not in names:
        raise Unavailable('power I/O clock must reference an explicit timing clock')
    lines += ['set data_inputs {}', 'foreach p [all_inputs] {', ' set n [get_full_name $p]', ' set is_clock 0']
    for clock in c['clocks']:
        lines += [' if {$n eq ' + tq(clock["port"]) + '} {set is_clock 1}']
    lines += [' if {!$is_clock} {lappend data_inputs $p}', '}', 'if {[llength $data_inputs]} {', f'set_input_delay {c["input_delay_ns"]} -clock {tq(io_clock)} $data_inputs', f'set_input_transition {c["input_transition_ns"]} $data_inputs', '}', 'if {[llength [all_outputs]]} {', f'set_output_delay {c["output_delay_ns"]} -clock {tq(io_clock)} [all_outputs]', f'set_load {c["output_load_pf"]} [all_outputs]', '}']
    return '\n'.join(lines) + '\n'


def exact_window_ticks(start_ns, end_ns, scale_ns_exact, exact_window=None):
    """Map time units to VCD ticks without snapping a fractional physical time."""
    try:
        with localcontext() as ctx:
            ctx.prec = 100
            scale = Decimal(str(scale_ns_exact))
            if not scale.is_finite() or scale <= 0:
                raise Unavailable('invalid VCD time unit')
            if exact_window is not None:
                if not isinstance(exact_window, dict):
                    raise Unavailable('invalid exact window descriptor')
                a, b = exact_window['start_tick'], exact_window['end_tick']
                if type(a) is not int or type(b) is not int or not 0 <= a < b:
                    raise Unavailable('invalid exact window integer bounds')
                unit = Decimal(str(exact_window['time_unit_s']))
                if not unit.is_finite() or unit <= 0:
                    raise Unavailable('invalid exact window time unit')
                ns_a = Decimal(a) * unit * Decimal(1000000000)
                ns_b = Decimal(b) * unit * Decimal(1000000000)
                # Legacy ns fields remain a display/transport cross-check only.
                # They never choose or round the authoritative physical ticks.
                for display, exact in ((start_ns,ns_a),(end_ns,ns_b)):
                    observed, expected = float(display), float(exact)
                    if not math.isfinite(observed) or not math.isfinite(expected) or abs(observed-expected) > 4*math.ulp(expected):
                        raise Unavailable('exact and displayed window bounds disagree')
            else:
                ns_a, ns_b = Decimal(str(start_ns)), Decimal(str(end_ns))
            if not ns_a.is_finite() or not ns_b.is_finite() or not 0 <= ns_a < ns_b:
                raise Unavailable('invalid measurement time window')
            first, last = ns_a / scale, ns_b / scale
            if first != first.to_integral_value() or last != last.to_integral_value():
                raise Unavailable('window boundaries must be integer VCD ticks')
            first, last = int(first), int(last)
            if last <= first:
                raise Unavailable('window has zero effective VCD duration')
            duration_ns = float(Decimal(last-first)*scale)
            if not math.isfinite(duration_ns) or duration_ns <= 0:
                raise Unavailable('window duration is not representable')
            return first,last,duration_ns
    except (InvalidOperation,TypeError,ValueError,KeyError,OverflowError) as exc:
        raise Unavailable('invalid exact measurement window: '+str(exc)) from exc


def vcd_window(source, dest, scope, start_ns, end_ns, exact_window=None):
    """Stream original VCD once; produce exact [start,end) window and per-bit stats.

    Values at the left boundary initialize the window (no initial X->0 transition).
    No values at the right boundary contribute. X/Z are never converted to 0/1.
    """
    scopes, declarations, header = [], {}, []
    scale_ns = None
    scale_ns_exact = None
    with open(source) as f, open(dest, 'w') as out:
        # VCD header directives may span lines.
        directive = ''
        for line in f:
            header.append(line)
            directive += ' ' + line.strip()
            if '$end' not in directive:
                continue
            toks = directive.split()
            directive = ''
            if toks[0] == '$timescale':
                m = re.fullmatch(r'(\d+)(s|ms|us|ns|ps|fs)', ''.join(toks[1:-1]))
                if not m:
                    raise Unavailable('unsupported VCD timescale')
                scale_ns_exact = Decimal(m[1]) * {'s': Decimal('1e9'), 'ms': Decimal('1e6'), 'us': Decimal('1e3'), 'ns': Decimal(1), 'ps': Decimal('1e-3'), 'fs': Decimal('1e-6')}[m[2]]
                scale_ns = float(scale_ns_exact)
            elif toks[0] == '$scope':
                scopes.append(toks[2])
            elif toks[0] == '$upscope':
                scopes.pop()
            elif toks[0] == '$var':
                width, code = int(toks[2]), toks[3]
                name = '/'.join(scopes + [toks[4].lstrip('\\')])
                # Vector references retain their declaration range for bit expansion.
                rng = ''.join(toks[5:-1])
                declarations.setdefault(code, {'width': width, 'aliases': []})
                if declarations[code]['width'] != width:
                    raise Unavailable('VCD alias width mismatch')
                declarations[code]['aliases'].append((name, rng))
            elif toks[0] == '$enddefinitions':
                break
        if scale_ns is None or not declarations:
            raise Unavailable('VCD missing timescale/declarations')
        start, end, duration_ns = exact_window_ticks(start_ns,end_ns,scale_ns_exact,exact_window)
        states = {code: 'x' * d['width'] for code, d in declarations.items()}
        stats = {code: [{'zero': 0, 'one': 0, 'x': 0, 'z': 0, 'x_events': 0, 'z_events': 0, 'transitions': 0, 'first_transition': None, 'last_transition': None, 'min_transition_gap': None, 'max_transition_gap': None} for _ in range(d['width'])] for code, d in declarations.items()}
        last = {code: start for code in declarations}
        now, maximum, initialized, emitted_time = 0, 0, False, None
        after_end_dumpoff = 0
        out.writelines(header)
        def initialize():
            nonlocal initialized, emitted_time
            if not initialized:
                out.write('#0\n$dumpvars\n')
                for code, value in states.items():
                    out.write(('b' + value + ' ' + code if len(value) > 1 else value + code) + '\n')
                out.write('$end\n')
                initialized, emitted_time = True, start
        def accrue(code, stop):
            stop = min(end, max(start, stop))
            dt = stop - last[code]
            if dt > 0:
                for bit, ch in enumerate(states[code]):
                    stats[code][bit][{'0': 'zero', '1': 'one', 'x': 'x', 'z': 'z'}[ch]] += dt
                last[code] = stop
        comment = False
        for line in f:
            line = line.strip()
            if not line:
                continue
            if comment:
                comment = '$end' not in line
                continue
            if line.startswith('$comment'):
                comment = '$end' not in line
                continue
            if line.startswith('$dumpoff'):
                if now < end:raise Unavailable('VCD dumpoff before or inside the measurement window is not accepted')
                after_end_dumpoff += 1
                continue
            if line.startswith('$'):
                continue
            if line.startswith('#'):
                new = int(line[1:])
                if new < now:
                    raise Unavailable('non-monotonic VCD time')
                now = new
                maximum = max(maximum, now)
                if now > start:
                    initialize()
                continue
            if line[0] in '01xXzZ':
                value, code = line[0].lower(), line[1:].strip()
            elif line[0] in 'bB':
                fields = line[1:].split()
                if len(fields) != 2:
                    raise Unavailable('malformed VCD vector')
                value, code = fields[0].lower(), fields[1]
            else:
                raise Unavailable('unsupported VCD event type (only four-state digital values supported)')
            if code not in declarations:
                raise Unavailable('VCD event for undeclared identifier')
            width = declarations[code]['width']
            if len(value) > width or any(ch not in '01xz' for ch in value):
                raise Unavailable('invalid VCD value')
            value = value.rjust(width, value[0] if value[0] in 'xz' else '0')
            if now <= start:
                states[code] = value
            elif now < end:
                initialize()
                accrue(code, now)
                for bit, (old, new) in enumerate(zip(states[code], value)):
                    if new in 'xz':
                        stats[code][bit][new+'_events'] += 1
                    if old in '01' and new in '01' and old != new:
                        item = stats[code][bit]
                        item['transitions'] += 1
                        previous = item['last_transition']
                        if previous is not None:
                            gap = now - previous
                            item['min_transition_gap'] = min(gap, item['min_transition_gap']) if item['min_transition_gap'] is not None else gap
                            item['max_transition_gap'] = max(gap, item['max_transition_gap']) if item['max_transition_gap'] is not None else gap
                        else:
                            item['first_transition'] = now-start
                        item['last_transition'] = now
                states[code] = value
                if emitted_time != now:
                    out.write(f'#{now-start}\n')
                    emitted_time = now
                out.write(('b' + value + ' ' + code if width > 1 else value + code) + '\n')
        if maximum < end:
            raise Unavailable('VCD ends before requested window')
        initialize()
        out.write(f'#{end-start}\n')
        names = {}
        for code, d in declarations.items():
            accrue(code, end)
            for name, rng in d['aliases']:
                if not name.startswith(scope.rstrip('/') + '/'):
                    continue
                rel = name[len(scope.rstrip('/'))+1:]
                if d['width'] == 1 and not rng:
                    indexes = [None]
                else:
                    m = re.fullmatch(r'\[(-?\d+)(?::(-?\d+))?\]', rng)
                    if not m:
                        raise Unavailable('vector declaration needs explicit bit range: ' + rel)
                    high, low = int(m[1]), int(m[2] or m[1])
                    indexes = list(range(high, low + (1 if high <= low else -1), 1 if high <= low else -1))
                    if len(indexes) != d['width']:
                        raise Unavailable('VCD range width mismatch')
                for i, idx in enumerate(indexes):
                    key = rel if idx is None else f'{rel}[{idx}]'
                    item = dict(stats[code][i], ticks=end-start)
                    item['duty'] = item['one'] / (end-start)
                    item['known_fraction'] = (item['one']+item['zero']) / (end-start)
                    if key in names and names[key] != item:
                        raise Unavailable('ambiguous VCD name: ' + key)
                    names[key] = item
    return names, {'timescale_ns': scale_ns, 'duration_ns': duration_ns, 'observed_signal_bits': len(names), 'source_max_time_ns': maximum*scale_ns,'after_end_dumpoff_ignored':after_end_dumpoff, 'semantics': '[start_ns,end_ns); initial value carries from preceding events; no X/Z coercion'}


def validate_activity_consumption(activity, pins, duration_ns, before_path, after_path):
    """Require every physical pin's measured activity to reach native power.

    The only allowed rate transformation is OpenSTA's unchanged min-slew cap;
    it is reported explicitly. Constants must equal the independently observed
    constant. Default clock/input/global/unknown/propagated origins never stand
    in for an annotated physical pin.
    """
    expected_pins = set(pins)
    if len(expected_pins)!=len(pins):raise Unavailable('duplicate mapped physical pin inventory')
    seen = set()
    errors = []
    error_count = 0
    clipped = []
    clipped_count = 0
    constant_count = 0
    def fail(pin,reason):
        nonlocal error_count
        error_count += 1
        if len(errors)<32:errors.append({'pin':pin,'reason':reason})
    def same(value, expected):
        if expected in (0.0,1.0):return value==expected
        return math.isclose(value,expected,rel_tol=3e-6,abs_tol=0.0)
    def integer(value):
        number=float(value)
        if not math.isfinite(number) or not number.is_integer():raise ValueError('non-integer audit flag/origin')
        return int(number)
    with open(before_path) as before, open(after_path) as after:
        for old,new in itertools.zip_longest(before,after):
            if old is None or new is None:raise Unavailable('native activity audit row counts differ')
            left,right=old.rstrip('\n').split('\t'),new.rstrip('\n').split('\t')
            if len(left)!=5 or len(right)!=9 or left[0]!=right[0]:raise Unavailable('native activity audit schema/name mismatch')
            pin=left[0]
            if pin not in expected_pins or pin in seen:raise Unavailable('native activity audit physical-pin set mismatch')
            seen.add(pin)
            raw_flag,raw_origin=integer(left[1]),integer(left[4])
            raw_rate,raw_duty=float(left[2]),float(left[3])
            flag,map_origin,origin=integer(right[1]),integer(right[4]),integer(right[7])
            map_rate,map_duty,rate,duty,slew=[float(right[i]) for i in (2,3,5,6,8)]
            values=(raw_rate,raw_duty,map_rate,map_duty,rate,duty,slew)
            if not all(math.isfinite(v) for v in values):fail(pin,'non-finite native activity audit');continue
            if raw_flag!=1 or flag!=1 or raw_origin!=3 or map_origin!=3:fail(pin,'physical pin lacks its own VCD annotation');continue
            if min(raw_rate,map_rate,rate)<0 or not all(0<=v<=1 for v in (raw_duty,map_duty,duty)) or slew<0:fail(pin,'invalid native density/duty/slew');continue
            source=activity.get(pin)
            if source is None:fail(pin,'physical pin absent from independent own VCD');continue
            observed_rate=source['transitions']/(duration_ns*1e-9)
            observed_duty=source['one']/source['ticks']
            if not same(raw_rate,observed_rate) or not same(raw_duty,observed_duty):fail(pin,'native annotation differs from independent own VCD counts');continue
            cap=1.0/slew if slew>0 else math.inf
            expected_rate=min(raw_rate,cap)
            if not same(map_rate,expected_rate) or not same(map_duty,raw_duty):fail(pin,'native annotation mutated beyond its min-slew rule');continue
            if origin==7:
                if raw_rate!=0 or raw_duty not in (0.0,1.0) or rate!=0 or duty!=raw_duty:fail(pin,'native constant overrides measured switching/state');continue
                constant_count+=1
            elif origin!=3 or not same(rate,expected_rate) or not same(duty,raw_duty):
                fail(pin,'measured activity was not consumed; default or unrelated activity used');continue
            if expected_rate<raw_rate:
                clipped_count+=1
                if len(clipped)<32:clipped.append({'pin':pin,'measured_density_per_s':raw_rate,'consumed_density_per_s':rate,'native_min_rf_slew_seconds':slew})
    if seen!=expected_pins:raise Unavailable('native activity audit does not cover every mapped physical pin')
    return {'format':'chip-native-physical-activity-consumption-v1','qualified':error_count==0,'physical_pins':len(pins),'audited_physical_pins':len(seen),'physical_pin_set_sha256':hashlib.sha256(json.dumps(sorted(expected_pins),separators=(',',':')).encode()).hexdigest(),'source':'independent own-VCD counts and immutable pre-propagation native annotation snapshot','default_activity_used':False if error_count==0 else None,'unannotated_or_mismatched_pins':error_count,'examples':errors,'constant_pins_consistent_with_VCD':constant_count,'native_slew_limited_pins':clipped_count,'native_slew_limit_examples':clipped,'density_policy':'measured VCD density; only the unchanged native minimum-RF-slew cap is permitted and explicitly counted','annotation_snapshot_sha256':sha(before_path),'consumed_activity_sha256':sha(after_path)}


def verify_activity_consumption_result(result, *, activity_path,pins_path,annotation_path,consumed_path,expected_payload_sha256):
    """Read-only observer API; callers supply their trusted artifact transport."""
    if result.get('status')!='ok' or result.get('sta_payload_sha256')!=expected_payload_sha256:
        raise Unavailable('successful new native metric and exact qualified payload required')
    recorded=result.get('activity_consumption',{})
    if not recorded.get('qualified') or recorded.get('default_activity_used') is not False:
        raise Unavailable('qualified physical-pin native consumption is absent')
    artifacts=recorded.get('artifacts',{})
    paths={'independent_vcd_activity':activity_path,'physical_pin_inventory':pins_path,'annotation_snapshot':annotation_path,'consumed_activity':consumed_path}
    for key,path in paths.items():
        if sha(path)!=artifacts.get(key,{}).get('sha256'):raise Unavailable('native audit artifact changed: '+key)
    activity=json.loads(Path(activity_path).read_text());pins=Path(pins_path).read_text().splitlines()
    verified=validate_activity_consumption(activity,pins,result['vcd']['duration_ns'],annotation_path,consumed_path)
    if not verified['qualified'] or any(recorded.get(key)!=value for key,value in verified.items()):
        raise Unavailable('physical-pin native consumption receipt does not reproduce')
    if result.get('coverage',{}).get('mapped_pins')!=len(pins) or result.get('native_annotation',{}).get('missing_mapped_pins')!=[]:
        raise Unavailable('native audit and ownmapped physical inventory differ')
    return verified


def measure(args):
    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=False)
    result = {'format': 'chip-power-metrics-v1', 'status': 'unavailable', 'power': None, 'method': 'native-opensta-own-mapped-vcd-v1', 'measurement_code_sha256': sha(__file__), 'scoring': 'diagnostic only; unavailable is not zero', 'limitations': ['pre-layout synthesis estimate; no extracted parasitics', 'zero-delay mapped simulation does not model physical glitches']}
    try:
        cfg = json.loads(Path(args.config).read_text())
        payload=cfg.get('sta_payload',{})
        expected_payload=Path(cfg['sta']['path']).resolve().parent.parent/'install/bin/sta'
        if not payload or Path(payload['path']).resolve()!=expected_payload or sha(expected_payload)!=payload.get('sha256'):raise Unavailable('actual STA payload is not independently pinned')
        if not any(ref.get('sha256')==payload['sha256'] and Path(ref['path']).resolve()==expected_payload for ref in cfg.get('pinned_files',[])):raise Unavailable('STA payload must be included in the sealed dependency context')
        result['sta_payload_sha256']=payload['sha256']
        manifest = json.loads(Path(args.manifest).read_text())
        result['bindings'] = {key: sha(getattr(args, key)) for key in ('config', 'manifest', 'netlist', 'vcd')}
        result['scope'] = args.scope
        result['window_ns'] = [args.start_ns, args.end_ns]
        if manifest.get('format') != 'chip-power-test-manifest-v1':
            raise Unavailable('unsupported trusted test manifest')
        if not isinstance(manifest.get('case_ids'), list) or not manifest['case_ids'] or not all(isinstance(c, str) and c for c in manifest['case_ids']) or len(set(manifest['case_ids'])) != len(manifest['case_ids']):
            raise Unavailable('trusted manifest must identify unique replayed case IDs')
        result['case_ids'] = manifest['case_ids']
        # Trusted verifier emits one manifest per implementation replay, bound to own artifacts.
        for key in ('netlist', 'vcd'):
            if manifest.get(key + '_sha256') != result['bindings'][key]:
                raise Unavailable('manifest/artifact SHA mismatch: ' + key)
        if manifest.get('scope') != args.scope or manifest.get('window_ns') != result['window_ns']:
            raise Unavailable('manifest/window or scope mismatch')
        if not all(re.fullmatch(r'[0-9a-f]{64}', manifest.get(k, '')) for k in ('testcase_manifest_sha256', 'stimulus_sha256')):
            raise Unavailable('missing hidden testcase/stimulus identity')
        result['testcase_manifest_sha256'] = manifest['testcase_manifest_sha256']
        result['stimulus_sha256'] = manifest['stimulus_sha256']
        for key in ('simulation_model_sha256', 'replay_driver_sha256'):
            if key in manifest:
                if not re.fullmatch(r'[0-9a-f]{64}', manifest[key]):
                    raise Unavailable('invalid simulation provenance SHA: ' + key)
                result[key] = manifest[key]
        for key in ('sta', 'liberty'):
            if sha(cfg[key]['path']) != cfg[key]['sha256']:
                raise Unavailable('fixed tool/technology SHA mismatch: ' + key)
        for item in cfg.get('pinned_files', []):
            if sha(item['path']) != item['sha256']:
                raise Unavailable('fixed runtime dependency SHA mismatch')
        model = cfg.get('simulation_model')
        if not model or sha(model['path']) != model['sha256']:
            raise Unavailable('fixed simulation model missing or SHA mismatch')
        if manifest.get('simulation_model_sha256') != model['sha256']:
            raise Unavailable('replay manifest does not bind the fixed simulation model')
        model_modules = set(re.findall(r'^module\s+([A-Za-z_][A-Za-z0-9_$]*)\s*(?:\(|;)', Path(model['path']).read_text(), re.M))
        if not model_modules:
            raise Unavailable('fixed simulation model declares no supported cell modules')
        activity, info = vcd_window(args.vcd, work/'window.vcd', args.scope, args.start_ns, args.end_ns,manifest.get('window_exact'))
        if 'window_exact' in manifest:result['window_exact']=manifest['window_exact']
        dump(work/'activity.json', activity)
        result['vcd'] = info
        header = sta_header(cfg, Path(args.netlist).resolve())
        preflight = 'if {[catch {\n' + header + '''
set f [open pins.tsv w]
set ignored [open nonphysical-pins.tsv w]
set boundary [open hierarchical-boundary-pins.tsv w]
foreach p [get_pins -hierarchical *] {
 if {[get_property $p is_hierarchical]} {
  puts $boundary "[get_full_name $p]\t[get_property $p direction]"
 } elseif {[get_property $p direction] in {input output inout}} {
  puts $f [get_full_name $p]
 } else {
  puts $ignored "[get_full_name $p]\t[get_property $p direction]"
 }
}
close $f
close $ignored
close $boundary
set f [open cells.tsv w]
foreach c [get_cells -hierarchical *] {
 if {![get_property $c is_hierarchical]} {puts $f [get_property $c ref_name]}
}
close $f
puts "POWER_HAS_READ_VCD=[expr {[llength [info commands read_vcd]] > 0}]"
puts "POWER_HAS_READ_SAIF=[expr {[llength [info commands read_saif]] > 0}]"
puts "POWER_HAS_REPORT_ACTIVITY=[expr {[llength [info commands report_activity_annotation]] > 0}]"
puts "POWER_HAS_REPORT_POWER=[expr {[llength [info commands report_power]] > 0}]"
set audit_version 0
if {[llength [info commands sta::power_activity_audit_version]]} {set audit_version [sta::power_activity_audit_version]}
puts "POWER_HAS_ACTIVITY_AUDIT_V2=[expr {$audit_version==2}]"
if {[llength [info commands read_vcd]]} {help read_vcd}
} err]} {puts stderr "POWER_ERROR: $err"; exit 2}
exit
'''
        log = run(cfg['sta']['path'], preflight, work, 'preflight', cfg['limits']['timeout_sec'])
        capabilities = {name: ('POWER_HAS_'+name+'=1') in log for name in ('READ_VCD', 'READ_SAIF', 'REPORT_ACTIVITY', 'REPORT_POWER','ACTIVITY_AUDIT_V2')}
        result['capabilities'] = capabilities
        if not capabilities['ACTIVITY_AUDIT_V2']:raise Unavailable('native activity-consumption audit version2 is required')
        cell_types = set((work/'cells.tsv').read_text().splitlines())
        missing_models = sorted(cell_types-model_modules)
        result['simulation_model_coverage'] = {'fixed_model_sha256': model['sha256'], 'available_cell_types': len(model_modules), 'mapped_cell_types': sorted(cell_types), 'missing_cell_types': missing_models}
        if missing_models:
            raise Unavailable('mapped cells lack fixed functional simulation models: ' + ', '.join(missing_models))
        pins = (work/'pins.tsv').read_text().splitlines()
        if not pins:
            raise Unavailable('mapped netlist contains no standard-cell pins')
        missing = [p for p in pins if p not in activity]
        unknown = [p for p in pins if p in activity and (activity[p]['known_fraction'] < 1 or activity[p]['x_events'] or activity[p]['z_events'])]
        totals = {k: sum(activity[p][k] for p in pins if p in activity) for k in ('zero', 'one', 'x', 'z', 'x_events', 'z_events', 'transitions')}
        result['coverage'] = {'mapped_pins': len(pins), 'waveform_observed_pins': len(pins)-len(missing), 'fraction': (len(pins)-len(missing))/len(pins), 'missing_pins': missing, 'unknown_pins': unknown, 'excluded_nonphysical_pins': (work/'nonphysical-pins.tsv').read_text().splitlines(), 'mapped_pin_activity_totals': totals, 'bit_time_unit': 'VCD ticks', 'xz_policy': 'any X/Z bit-time on physical mapped pins makes power unavailable'}
        boundary = (work/'hierarchical-boundary-pins.tsv').read_text().splitlines()
        if {row.split('\t', 1)[0] for row in boundary} & set(pins):
            raise Unavailable('hierarchical boundary pin inventory overlaps the physical leaf-pin inventory')
        if boundary:
            # Flat netlists have none; their receipt keeps its original fields.
            result['coverage']['excluded_hierarchical_boundary_pins'] = len(boundary)
            result['coverage']['hierarchical_boundary_pin_inventory_sha256'] = sha(work/'hierarchical-boundary-pins.tsv')
            result['coverage']['hierarchical_boundary_policy'] = 'pins of hierarchical instances are not physical; only leaf standard-cell pins are annotated, consumed and required'
        result['clock_activity_policy'] = 'Native own-VCD activity only, including every physical clock pin; no clock activity injection. Fixed private stimulus/driver defines the actual workload clock cadence; SDC remains the identical A/D timing/slew/load reference.'
        clocks = []
        for clock in cfg['constraints']['clocks']:
            port = clock.get('port')
            if port is None:
                clocks.append({'name': clock['name'], 'virtual': True, 'valid': True})
                continue
            a = activity.get(port) or activity.get(port+'[0]')
            clocks.append({'port': port, 'observed': a, 'sdc_period_ns': clock['period_ns'], 'valid': bool(a and a['known_fraction'] == 1 and not a['x_events'] and not a['z_events'])})
        for clock in cfg['constraints'].get('generated_clocks', []):
            port = clock['target']['name']
            a = activity.get(port) or activity.get(port+'[0]')
            source = next(root for root in cfg['constraints']['clocks'] if root['name'] == clock['source_clock'])
            clocks.append({'port': port, 'name': clock['name'], 'source_clock': clock['source_clock'],
                           'observed': a, 'sdc_period_ns': source['period_ns'],
                           'valid': bool(a and a['known_fraction'] == 1 and not a['x_events'] and not a['z_events'])})
        result['clocks'] = clocks
        if missing or unknown:
            raise Unavailable('own VCD does not cover every mapped pin with known values')
        if not all(c['valid'] for c in clocks):
            raise Unavailable('own clock waveform disagrees with fixed timing configuration')
        if not capabilities['READ_VCD'] or not capabilities['REPORT_POWER']:
            raise Unavailable('fixed OpenSTA lacks native read_vcd/report_power; input/default activity propagation is not a measured substitute')
        if not capabilities['REPORT_ACTIVITY']:
            raise Unavailable('native annotation coverage reporter unavailable; cannot exclude default activity')
        # No handwritten internal pin injection or propagation fallback. Original VCD scope remains intact.
        script = 'if {[catch {\n' + header
        script += f'read_vcd -scope {tq(args.scope)} {tq(work/"window.vcd")}\n'
        script += 'puts "POWER_ANNOTATION_BEGIN"\nreport_activity_annotation -report_unannotated -report_annotated\nputs "POWER_ANNOTATION_END"\n'
        script += r'''set activity_pins {}
set f [open annotated-activity.tsv w]
foreach p [get_pins -hierarchical *] {
 if {![get_property $p is_hierarchical] && [get_property $p direction] in {input output inout}} {
  lappend activity_pins $p
  set row [linsert [sta::power_activity_annotation_values $p] 0 [get_full_name $p]]
  puts $f [join $row "\t"]
 }
}
close $f
'''
        script += 'puts "POWER_REPORT_BEGIN"\nreport_power -digits 12\nputs "POWER_REPORT_END"\n'
        script += r'''set f [open consumed-activity.tsv w]
foreach p $activity_pins {
 set row [linsert [sta::power_activity_consumed_values $p [sta::cmd_scene]] 0 [get_full_name $p]]
 puts $f [join $row "\t"]
}
close $f
'''

        script += '} err]} {puts stderr "POWER_ERROR: $err"; exit 2}\nexit\n'
        log = run(cfg['sta']['path'], script, work, 'measure', cfg['limits']['timeout_sec'])
        annotation = log.split('POWER_ANNOTATION_BEGIN', 1)[1].split('POWER_ANNOTATION_END', 1)[0]
        unannotated = re.search(r'^unannotated\s+(\d+)\s*$', annotation, re.M)
        if not unannotated or int(unannotated[1]) != 0:
            raise Unavailable('OpenSTA has unannotated pins; default/propagated activity is not accepted')
        annotated_section = annotation.split('Annotated pins:', 1)[-1].split('Unannotated pins:', 1)[0]
        native_pins = set(re.findall(r'^\s*vcd\s+(\S+)\s*$', annotated_section, re.M))
        result['native_annotation'] = {'unannotated': 0, 'vcd_pin_count': len(native_pins), 'missing_mapped_pins': sorted(set(pins)-native_pins)}
        if set(pins)-native_pins:
            raise Unavailable('OpenSTA did not annotate every mapped pin from its own VCD')
        consumption=validate_activity_consumption(activity,pins,info['duration_ns'],work/'annotated-activity.tsv',work/'consumed-activity.tsv')
        consumption['artifacts']={key:{'path':name,'sha256':sha(work/name)} for key,name in [('physical_pin_inventory','pins.tsv'),('independent_vcd_activity','activity.json'),('annotation_snapshot','annotated-activity.tsv'),('consumed_activity','consumed-activity.tsv')]}
        result['activity_consumption']=consumption
        dump(work/'activity-consumption.json',consumption)
        if not consumption['qualified']:raise Unavailable('not every physical pin consumed its measured own-VCD activity')
        section = log.split('POWER_REPORT_BEGIN', 1)[1].split('POWER_REPORT_END', 1)[0]
        m = re.search(r'^Total\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)', section, re.M)
        if not m:
            raise Unavailable('cannot parse OpenSTA total power')
        values = [float(x) for x in m.groups()]
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise Unavailable('invalid OpenSTA power values')
        result['power'] = dict(zip(('internal_w', 'switching_w', 'leakage_w', 'total_w'), values))
        result['status'] = 'ok'
        result['window_vcd_sha256'] = sha(work/'window.vcd')
    except (Unavailable, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        result['reason'] = str(exc)
    dump(args.output, result)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('config', 'manifest', 'netlist', 'vcd', 'scope', 'work', 'output'):
        p.add_argument('--'+arg, required=True)
    p.add_argument('--start-ns', type=float, required=True)
    p.add_argument('--end-ns', type=float, required=True)
    r = measure(p.parse_args())
    print(json.dumps({'status': r['status'], 'reason': r.get('reason'), 'power': r['power']}))
    raise SystemExit(0 if r['status'] == 'ok' else 2)
