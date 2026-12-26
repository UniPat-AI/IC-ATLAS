"""Fixed-boundary, activity-loaded two-rail static IR analysis and raw replay."""
import argparse
import csv
from decimal import Decimal
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

INPUT_KEYS = ('odb', 'tech_lef', 'cell_lef', 'liberty', 'spef', 'vcd', 'sdc',
              'rc_setup', 'openroad_checks', 'reference_power', 'activity_result')
TOOL_SHA = 'f88d5346b0a53707d6a22dedbb5bdef1977b765e1b214d01f900f771bccd2473'
OPENROAD = '/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad'
KINDS = {'CORE_ANTENNACELL', 'CORE_WELLTAP', 'CORE_SPACER', 'CORE_FEEDTHROUGH'}
CHECKS = ('pg_pins', 'pg_connectivity', 'supply_contact_coverage', 'source_mapping', 'load_current',
          'voltage_coverage', 'paired_supply_loss')
NODE = re.compile(r'(?:Node|ITermNode|BPinNode)_([A-Za-z0-9]+)_(-?\d+)_(-?\d+)\Z')
SOURCE_FILES = ('static_ir.tcl', 'static_ir_common.tcl')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1 << 20), b''): h.update(block)
    return h.hexdigest()


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise ValueError('duplicate JSON key: ' + key)
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def table(raw, delimiter='\t'):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8')), delimiter=delimiter)
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError('invalid IR table header')
    rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError('invalid IR table row')
    return rows


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('invalid finite IR value')
    return value


def policy_valid(policy):
    if (type(policy) is not dict or type(policy.get('schema_version')) is not int
            or policy['schema_version'] != 2 or policy.get('policy') != POLICY
            or policy.get('source_mapping') != MAPPING or policy.get('dbu_per_um') != 1000
            or type(policy.get('nominal_voltage_v')) not in (int, float) or policy['nominal_voltage_v'] != 1.8
            or type(policy.get('threshold_mv')) not in (int, float) or policy['threshold_mv'] != 54.0
            or policy.get('corner') != 'tt_025C_1v80' or policy.get('layer') != 'met5'
            or type(policy.get('dbu_per_um')) is not int or policy['dbu_per_um'] <= 0
            or type(policy.get('sources')) is not dict
            or set(policy.get('sources', {})) != {'VDD','VSS'}):
        raise ValueError('unsupported fixed IR policy')
    if (any(type(policy.get(k)) is not str or not policy[k] for k in ('task','top','dut_scope'))
            or number(policy.get('activity_period_ns')) <= 0):
        raise ValueError('invalid task activity policy')
    for rail, voltage in (('VDD',1.8),('VSS',0.0)):
        sources = policy['sources'][rail]
        if type(sources) is not list or len(sources) != 4: raise ValueError('expected four fixed contacts')
        locations = set()
        for source in sources:
            if (type(source) is not dict or source.get('layer') != 'met5' or number(source.get('width_um')) != 1.0
                    or number(source.get('voltage')) != voltage):
                raise ValueError('invalid contact layer, size, or voltage')
            xy = (number(source.get('x_um')), number(source.get('y_um')))
            if xy in locations: raise ValueError('duplicate fixed contact')
            locations.add(xy)
    return policy


def paired(vdd, vss):
    if not vdd or set(vdd) != set(vss): raise ValueError('missing paired voltage instance')
    result = []
    for name in sorted(vdd):
        if not vdd[name] or not vss[name]: raise ValueError('empty terminal voltage')
        if any(not -1e-6 <= number(v) <= 1.800001 for v in (*vdd[name], *vss[name])):
            raise ValueError('invalid paired voltage')
        supply, ground = min(vdd[name]), max(vss[name])
        loss = Decimal('1.8') - Decimal(str(supply)) + Decimal(str(ground))
        if loss < Decimal('-0.000002'): raise ValueError('nonphysical paired voltage')
        result.append({'instance':name, 'vdd_min_v':supply, 'vss_max_v':ground,
                       'loss_mv':float(max(Decimal(0),loss)*1000)})
    return result


def spice(raw, *, source_ids=None):
    currents, sources, nodes = {}, [], set()
    sink = None
    resistor_count = 0
    for line in raw.decode().splitlines():
        if line.startswith('* Sink for '):
            if sink is not None: raise ValueError('unconsumed SPICE sink name')
            sink = line[len('* Sink for '):]
        elif re.match(r'R\d+ ', line):
            fields = line.split()
            if len(fields) != 4 or fields[0] != 'R'+str(resistor_count) or not fields[3].startswith('R='):
                raise ValueError('incomplete resistive network')
            resistor_count += 1
            if any(NODE.fullmatch(n) is None for n in fields[1:3]) or not number(float(fields[3][2:])) > 0:
                raise ValueError('invalid network node or resistance')
            nodes.update(fields[1:3])
        elif re.match(r'I\d+ ', line):
            fields = line.split()
            if len(fields)!=5 or fields[2:4]!=['0','DC'] or not sink or fields[1] not in nodes:
                raise ValueError('invalid native current source')
            value = number(float(fields[4]))
            if value < 0 or sink in currents: raise ValueError('negative or duplicate native sink')
            currents[sink] = value
            sink = None
        elif re.match(r'V\d+ ', line):
            fields = line.split()
            if len(fields)!=5 or fields[2:4]!=['0','DC'] or fields[1] not in nodes:
                raise ValueError('invalid native source')
            match = NODE.fullmatch(fields[1])
            layer,x,y = match.groups()
            voltage = number(float(fields[4]))
            sources.append({'layer':layer,'x':int(x),'y':int(y),'voltage':voltage})
            if source_ids is not None:
                source_ids.add((fields[1], voltage))
        elif line and not line.startswith(('*','.')):
            raise ValueError('unrecognized native SPICE record')
    if sink is not None or not resistor_count or not sources or not raw.decode().rstrip().endswith('.END'):
        raise ValueError('incomplete native SPICE evidence')
    return currents,sources,nodes


POLICY = "fixed-met5-native-pdnsim-v2"
MAPPING = {
    "mode": "openroad-vsrc",
    "max_center_distance_um": 5.0,
    "metric": "euclidean",
    "support": "same-rail-met5-swire-union",
    "neighborhood": "centered-10um-square",
    "ownership": "disjoint-nonempty-native-source-sets",
}
RAILS = {"VDD": 1.8, "VSS": 0.0}


def metal(shapes, rail):
    return [tuple(int(s[k]) for k in ("xmin", "ymin", "xmax", "ymax"))
            for s in shapes if (s["net"], s["layer"], s["kind"]) == (rail, "met5", "swire")]


def center(point, dbu):
    return tuple(round(point[k] * dbu) for k in ("x_um", "y_um"))


def local_metal(rects, x, y, radius):
    for a, b, c, d in rects:
        left, right = max(a, x-radius), min(c, x+radius)
        bottom, top = max(b, y-radius), min(d, y+radius)
        if left < right and bottom < top:
            yield left, bottom, right, top


def covered(rects, x, y, half):
    # Horizontal sweep independent of the Tcl preflight's vertical sweep.
    clipped = list(local_metal(rects, x, y, half))
    cuts = sorted({y-half, y+half} | {v for _, b, _, d in clipped for v in (b, d)})
    for lo, hi in zip(cuts, cuts[1:]):
        edge = x-half
        for a, c in sorted((a, c) for a, b, c, d in clipped if b <= lo and d >= hi):
            if a > edge:
                return False
            edge = max(edge, c)
        if edge < x+half:
            return False
    return True


def component(rects, x, y, radius):
    # Geometry only. A shared edge conducts. A corner alone cannot bridge a gap.
    remaining = set(local_metal(rects, x, y, radius))
    active = [r for r in remaining if r[0] <= x <= r[2] and r[1] <= y <= r[3]]
    remaining.difference_update(active)
    for a, b, c, d in active:
        adjacent = set()
        for rect in remaining:
            u, v, w, z = rect
            dx, dy = min(c, w)-max(a, u), min(d, z)-max(b, v)
            if min(dx, dy) >= 0 and max(dx, dy) > 0:
                adjacent.add(rect)
        active.extend(adjacent)
        remaining.difference_update(adjacent)
    return active


def geometry_coverage(policy, shapes):
    dbu = policy["dbu_per_um"]
    rows = []
    for rail in RAILS:
        rects = metal(shapes, rail)
        for i, point in enumerate(policy["sources"][rail]):
            ok = covered(rects, *center(point, dbu), dbu//2)
            rows.append({"net": rail, "ordinal": i, "covered": ok})
    return rows


def location_lines(points):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    for point in points:
        writer.writerow([point[k] for k in ("x_um", "y_um", "width_um", "voltage")])
    return f.getvalue().encode()


def authenticated_contacts(read, policy, shapes):
    for rail, points in policy["sources"].items():
        if read(rail + ".loc") != location_lines(points):
            raise ValueError("native contact file differs from policy")
    rows = geometry_coverage(policy, shapes)
    expected = [dict(net=r["net"], ordinal=str(r["ordinal"]), covered=str(int(r["covered"])))
                for r in rows]
    if table(read("supply_contacts.tsv")) != expected:
        raise ValueError("contact union disagrees with native preflight")
    return rows


def probe_keys(read, rail, i, point, nodes, *, source_ids=None):
    prefix = f"{rail}.{i}"
    if read(prefix+".loc") != location_lines([point]):
        raise ValueError("contact probe input differs from policy")
    keys = []
    for j, line in enumerate(read(prefix+".sources").decode().splitlines()):
        fields = line.split()
        if (len(fields) != 5 or fields[0] != f"V{j}" or fields[2:4] != ["0", "DC"]
                or fields[1] not in nodes or not NODE.fullmatch(fields[1])):
            raise ValueError("invalid native contact probe record")
        layer, x, y = NODE.fullmatch(fields[1]).groups()
        voltage = number(float(fields[4]))
        keys.append((layer, int(x), int(y), voltage))
        if source_ids is not None:
            source_ids.add((fields[1], voltage))
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("empty or duplicate native probe evidence")
    return keys


def audit_sources(read, policy, rail, shapes, sources, nodes, *, joint_source_ids=None):
    dbu = policy["dbu_per_um"]
    radius = round(MAPPING["max_center_distance_um"] * dbu)
    rects = metal(shapes, rail)
    actual = {(s["layer"], s["x"], s["y"], s["voltage"]) for s in sources}
    if len(actual) != len(sources):
        raise ValueError("duplicate native voltage source")
    owners, rows = {}, []
    probed_source_ids = set()
    for i, point in enumerate(policy["sources"][rail]):
        x, y = center(point, dbu)
        support = component(rects, x, y, radius)
        row = dict(net=rail, ordinal=i, center_dbu=[x, y], sources=[], errors=[])
        for key in probe_keys(read, rail, i, point, nodes, source_ids=probed_source_ids):
            layer, u, v, voltage = key
            if key in owners:
                row["errors"].append("merged_contacts")
                rows[owners[key]]["errors"].append("merged_contacts")
            else:
                owners[key] = i
            dx, dy = u-x, v-y
            if layer != "met5" or voltage != RAILS[rail]:
                row["errors"].append("wrong_source_layer_or_voltage")
            if dx*dx + dy*dy > radius*radius:
                row["errors"].append("source_displacement_exceeded")
            elif not any(a <= u <= c and b <= v <= d for a, b, c, d in support):
                row["errors"].append("source_off_local_conductor")
            row["sources"].append(dict(layer=layer, voltage_v=voltage, xy_dbu=[u, v],
                offset_um=[dx/dbu, dy/dbu], distance_um=math.hypot(dx, dy)/dbu,
                in_window=max(abs(dx), abs(dy)) <= dbu//2))
        rows.append(row)
    if set(owners) != actual:
        raise ValueError("single-contact probes disagree with all-contact sources")
    # PDNSim can connect distinct Node and BPinNode identifiers at the same coordinates.
    if joint_source_ids is not None and joint_source_ids != probed_source_ids:
        raise ValueError("single-contact probes disagree with all-contact SPICE node identities")
    return rows


def mapping_summary(rows):
    sources = [s for row in rows for s in row["sources"]]
    return dict(policy=POLICY, contacts=rows,
                unique_sources=len({(r["net"], *s["xy_dbu"]) for r in rows for s in r["sources"]}),
                outside_window=sum(not s["in_window"] for s in sources),
                max_offset_um=max(s["distance_um"] for s in sources),
                passed=not any(r["errors"] for r in rows))


def source_identities():
    module=Path(__file__).resolve().parent
    return {name:file_sha(module/name) for name in SOURCE_FILES}


def execution_valid(execution, source_hashes):
    argv=execution.get('argv') if type(execution) is dict else None
    if (type(argv) is not list or len(argv)!=4 or any(type(v) is not str for v in argv)
            or argv[:3]!=[OPENROAD,'-no_init','-exit'] or not Path(argv[3]).is_absolute()
            or Path(argv[3]).name!='static_ir.tcl'
            or type(execution.get('returncode')) is not int or execution['returncode'] not in (0,3)
            or execution.get('timed_out') is not False or execution.get('output_error')
            or execution.get('log')!='openroad.log' or execution.get('source_sha256')!=source_hashes):
        raise ValueError('IR native process identity or completion differs')


def analyze_contact_rejection(read, policy):
    log=read('openroad.log').decode().splitlines()
    for marker in ('IC_ATLAS_IR_CONTACTS_CHECKED=1',
                   'IC_ATLAS_IR_DESIGN_REJECT=uncovered_supply_contact',
                   'IC_ATLAS_IR_OPENROAD_SHA256='+TOOL_SHA,
                   'IC_ATLAS_PG_NET=VDD;type=POWER;passed=1',
                   'IC_ATLAS_PG_NET=VSS;type=GROUND;passed=1'):
        if log.count(marker)!=1: raise ValueError('unproven IR contact rejection')
    if 'IC_ATLAS_STATIC_IR_COMPLETE=1' in log: raise ValueError('conflicting native IR outcome')
    die=table(read('die.tsv'))
    if len(die)!=1 or int(die[0]['dbu'])!=policy['dbu_per_um']: raise ValueError('IR DBU mismatch')
    contacts=authenticated_contacts(read,policy,table(read('pg_shapes.tsv')))
    if all(row['covered'] for row in contacts):
        raise ValueError('unproven uncovered supply contact')
    return {'checks':{name:name in ('pg_pins','pg_connectivity') for name in CHECKS},
            'metrics':{'threshold_mv':54.0,'nominal_voltage_v':1.8},
            'worst_instance':None,'native_current_checks':{},
            'rejection':{'reason':'uncovered_supply_contact','contacts':contacts,
                         'not_run':['source_mapping','load_current','voltage_coverage','paired_supply_loss']}}


# Agreement of two measurements and the deliberate change of load for
# PDNSim are separate budgets. The latter gets one tenth of the native
# current tolerance. It never changes the workload energy used for Q.
SIGNED_POWER_PPM = 10
CLAMP_BUDGET_PPM = 100


def power_balance(total, signed, negative, injected):
    """Account for negative STA totals clipped to zero on the IR rails."""
    for value in (total, signed, negative, injected):
        number(value)
    if total <= 0 or negative < 0 or injected < 0:
        raise ValueError('invalid IR workload or load correction')
    disagreement = abs(signed - total)
    if disagreement > total * (SIGNED_POWER_PPM / 1e6):
        raise ValueError(f'IR signed power disagreement {disagreement/total*1e6:.6g} ppm exceeds {SIGNED_POWER_PPM} ppm')
    if negative > total * (CLAMP_BUDGET_PPM / 1e6):
        raise ValueError(f'IR negative load correction {negative/total*1e6:.6g} ppm exceeds {CLAMP_BUDGET_PPM} ppm')
    if not math.isclose(injected, signed + negative, rel_tol=1e-10, abs_tol=1e-18):
        raise ValueError('IR corrected load differs from signed power plus correction')
    return {
        'workload_w': total, 'signed_w': signed, 'injected_w': injected,
        'negative_correction_w': negative,
        'signed_error_ppm': disagreement / total * 1e6,
        'negative_correction_ppm': negative / total * 1e6,
        'signed_limit_ppm': SIGNED_POWER_PPM, 'correction_limit_ppm': CLAMP_BUDGET_PPM,
    }


def check_physical_activity(missing, inventory):
    """Only unambiguous OpenSTA spellings of physical diode pins are aliases."""
    owners = {}
    for name in inventory:
        display = re.sub(r'\\\[([0-9]+)\\\]', r'[\1]', name)
        owners.setdefault(display, []).append(name)
    seen = set()
    for pin in missing:
        name, sep, terminal = pin.rpartition("/")
        if not sep or not name or not terminal:
            raise ValueError("invalid physical activity pin")
        display = re.sub(r'\\\[([0-9]+)\\\]', r'[\1]', name)
        matches = owners.get(display, [])
        if len(matches) != 1:
            raise ValueError("unknown or ambiguous activity instance")
        raw = matches[0]
        kind = inventory[raw]["type"]
        if kind not in KINDS or (raw != name and
                (name != display or kind != "CORE_ANTENNACELL" or terminal != "DIODE")):
            raise ValueError("unannotated logic activity")
        if (raw, terminal) in seen:
            raise ValueError("duplicate physical activity pin")
        seen.add((raw, terminal))


def analyze_raw(read, policy, load_scale=1.0):
    policy_valid(policy)
    if number(load_scale)!=1.0: raise ValueError('production IR requires unit load scale')
    log=read('openroad.log').decode()
    for marker in ('IC_ATLAS_STATIC_IR_COMPLETE=1', 'IC_ATLAS_IR_INJECTION_POLICY=native_plus_delta_v1',
                   'IC_ATLAS_IR_OPENROAD_SHA256='+TOOL_SHA,
                   'IC_ATLAS_PG_NET=VDD;type=POWER;passed=1','IC_ATLAS_PG_NET=VSS;type=GROUND;passed=1'):
        if log.splitlines().count(marker)!=1: raise ValueError('missing/duplicate native marker: '+marker)
    scales=re.findall(r'^IC_ATLAS_IR_LOAD_SCALE=(.+)$',log,re.M)
    if len(scales)!=1 or float(scales[0])!=load_scale: raise ValueError('incorrect IR load scale')
    instances=table(read('instances.tsv'))
    inventory={r['instance']:r for r in instances}
    if not inventory or len(inventory)!=len(instances): raise ValueError('invalid instance inventory')
    pg=table(read('pg_pins.tsv'))
    if not pg or any(r['result']!='ok' or r['instance'] not in inventory for r in pg):
        raise ValueError('PG pin qualification failed')
    pg_keys={(r['instance'],r['pin'],r['net']) for r in pg}
    if len(pg_keys)!=len(pg): raise ValueError('duplicate trusted PG terminal')
    physical=table(read('physical_pg_terminals.tsv'))
    if len(physical)!=len(pg_keys) or {(r['instance'],r['pin'],r['net']) for r in physical}!=pg_keys:
        raise ValueError('physical PG inventory differs from trusted pin inventory')
    endpoints={rail:{(r['instance'],r['pin']) for r in physical if r['net']==rail and int(r['geometry_count'])>0}
               for rail in ('VDD','VSS')}
    if any(not s for s in endpoints.values()): raise ValueError('empty PG endpoints')
    power_rows=table(read('instance_power.tsv'))
    power={}
    for row in power_rows:
        name=row['instance']
        if name in power or name not in inventory: raise ValueError('unknown or duplicate instance power')
        values=[number(float(row[k])) for k in ('internal_w','switching_w','leakage_w','total_w','injected_w','additional_w')]
        internal,switching,leakage,total,target,extra=values
        if not math.isclose(internal+switching+leakage,total,rel_tol=1e-5,abs_tol=1e-16):
            raise ValueError('instance power components disagree')
        if not math.isclose(target,max(total,0),rel_tol=1e-10,abs_tol=1e-18) or not math.isclose(total+extra,target,rel_tol=1e-10,abs_tol=1e-18):
            raise ValueError('incorrect additive load correction')
        power[name]=target
    if not power or any(r['type'] not in KINDS for n,r in inventory.items() if n not in power):
        raise ValueError('missing logic power')
    measured=parse_json(read('power.json'))
    reference=parse_json(read('input_reference_power.json'))
    if measured!=reference: raise ValueError('activity power replay differs from authenticated power')
    total=number(measured['Total']['total'])
    signed=math.fsum(float(r['total_w']) for r in power_rows)
    negative=-math.fsum(min(0,float(r['total_w'])) for r in power_rows)
    balance = power_balance(total, signed, negative, math.fsum(power.values()))
    balance['negative_instances'] = sum(float(r['total_w']) < 0 for r in power_rows)
    annotation=read('activity_annotation.txt').decode()
    if annotation.splitlines().count('IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1')!=1:
        raise ValueError('activity annotation incomplete')
    counts={key:re.findall(r'^'+key+r'\s+(\d+)\s*$',annotation,re.M) for key in ('vcd','unannotated')}
    if len(counts['vcd'])!=1 or int(counts['vcd'][0])<=0 or len(counts['unannotated'])>1:
        raise ValueError('invalid annotation counts')
    missing=[]
    if 'Unannotated pins:' in annotation:
        missing=[r.strip() for r in annotation.split('Unannotated pins:',1)[1].splitlines()
                 if r.strip() and r.strip()!='IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1']
    if len(missing)!=int(counts['unannotated'][0] if counts['unannotated'] else '0'):
        raise ValueError('missing activity pin inventory')
    check_physical_activity(missing, inventory)
    shapes=table(read('pg_shapes.tsv'))
    die=table(read('die.tsv'))
    if len(die)!=1 or int(die[0]['dbu'])!=policy['dbu_per_um']: raise ValueError('IR DBU mismatch')
    for marker in ('IC_ATLAS_IR_CONTACTS_CHECKED=1','IC_ATLAS_IR_SOURCE_PROBES=VDD,4',
                   'IC_ATLAS_IR_SOURCE_PROBES=VSS,4'):
        if log.splitlines().count(marker)!=1: raise ValueError('missing native contact evidence')
    contacts=authenticated_contacts(read,policy,shapes)
    if not all(r['covered'] for r in contacts):
        raise ValueError('native solve bypassed the contact preflight')
    voltage, currents_summary, mappings={}, {}, []
    for rail in ('VDD','VSS'):
        joint_source_ids = set()
        currents,sources,nodes=spice(read(rail+'.spice'), source_ids=joint_source_ids)
        mappings.extend(audit_sources(read,policy,rail,shapes,sources,nodes, joint_source_ids=joint_source_ids))
        per_instance={}
        for name,current in currents.items():
            inst,pin=name.rsplit('/',1)
            if (inst,pin) not in endpoints[rail] or inst not in power:
                raise ValueError('unknown native current terminal')
            per_instance.setdefault(inst,[]).append(current)
        for name,target in power.items():
            actual=1.8*math.fsum(per_instance.get(name,[]))
            if abs(actual-target)>0.001*abs(target)+1e-14: raise ValueError('incorrect instance current: '+name)
        target=math.fsum(power.values())
        actual=1.8*math.fsum(currents.values())
        if abs(actual-target)>0.001*target: raise ValueError('incorrect total native current')
        currents_summary[rail]={'current_a':actual/1.8,'intended_power_mw':target*1000,
                               'inferred_power_mw':actual*1000,'sink_count':len(currents)}
        entries=table(read(rail+'.csv'),',')
        keys=set()
        voltage[rail]={}
        for row in entries:
            key=(row['Instance'],row['Terminal'])
            v=number(float(row['Voltage']))
            if key in keys or key not in endpoints[rail] or not -1e-6<=v<=1.800001:
                raise ValueError('invalid or duplicate endpoint voltage')
            keys.add(key)
            x,y=(round(float(row[k])*policy['dbu_per_um']) for k in ('X location','Y location'))
            node='ITermNode_'+row['Layer']+'_'+str(x)+'_'+str(y)
            if node not in nodes: raise ValueError('voltage endpoint absent from native network')
            voltage[rail].setdefault(key[0],[]).append(v)
        if keys!=endpoints[rail]: raise ValueError('missing required physical PG terminal voltage')
    common=set(voltage['VDD']) & set(voltage['VSS'])
    positive={name for name,value in power.items() if value>0}
    if not positive<=common: raise ValueError('unpaired positive load')
    pairs=paired({n:voltage['VDD'][n] for n in common},{n:voltage['VSS'][n] for n in common})
    worst=max(pairs,key=lambda r:r['loss_mv'])
    checks={name:True for name in CHECKS}
    mapping=mapping_summary(mappings)
    checks['source_mapping']=mapping['passed']
    checks['paired_supply_loss']=worst['loss_mv']<=54.0
    return {'checks':checks, 'source_mapping':mapping,
        'metrics':{'worst_effective_loss_mv':worst['loss_mv'],
        'threshold_mv':54.0,'nominal_voltage_v':1.8,'activity_power_mw':total*1000,
        'paired_instances':len(pairs),'vdd_terminals':len(endpoints['VDD']),
        'vss_terminals':len(endpoints['VSS'])}, 'worst_instance':worst,
        'native_current_checks':currents_summary, 'power_balance':balance, 'paired_voltages':pairs}


def replay(read_artifact, policy, expected_inputs):
    policy_valid(policy)
    report=parse_json(read_artifact('result.json'))
    if (type(report) is not dict or type(report.get('schema_version')) is not int
            or report['schema_version']!=1 or report.get('input_sha256')!=expected_inputs):
        raise ValueError('IR input identity differs')
    if set(expected_inputs)!=set(INPUT_KEYS)|{'ir_policy'}: raise ValueError('IR input members differ')
    if any(type(v) is not str or re.fullmatch(r'[0-9a-f]{64}',v) is None for v in expected_inputs.values()):
        raise ValueError('invalid IR input identity')
    execution=report.get('execution',{})
    sources=source_identities()
    execution_valid(execution,sources)
    if (report.get('complete') is not True or type(report.get('errors')) is not list
            or report['errors']):
        # Keep a failed run unresolved and retain the specific diagnostic.
        errors = report.get('errors')
        if isinstance(errors, list) and errors and isinstance(errors[0], str):
            raise ValueError('IR native process incomplete: ' + errors[0][:180])
        raise ValueError('IR native process incomplete')
    cache={}
    for name,identity in report.get('artifacts',{}).items():
        if Path(name).name!=name or name in ('.','..','result.json'): raise ValueError('unsafe IR artifact')
        raw=read_artifact(name)
        if (type(identity.get('bytes')) is not int or digest(raw)!=identity['sha256']
                or len(raw)!=identity['bytes']): raise ValueError('IR artifact differs: '+name)
        cache[name]=raw
    if any(digest(cache[name])!=value for name,value in sources.items()): raise ValueError('IR source differs')
    if digest(cache['openroad.log'])!=execution.get('log_sha256'): raise ValueError('IR log identity differs')
    for key,name in (('ir_policy','ir_policy.json'),('reference_power','input_reference_power.json'),('activity_result','input_activity_result.json')):
        if digest(cache[name])!=expected_inputs[key]: raise ValueError('IR frozen input differs: '+key)
    if parse_json(cache['ir_policy.json'])!=policy: raise ValueError('IR policy differs')
    result=(analyze_raw(cache.__getitem__,policy) if execution['returncode']==0
            else analyze_contact_rejection(cache.__getitem__,policy))
    for key in ('checks','metrics','worst_instance','native_current_checks','power_balance','rejection','source_mapping'):
        if json.dumps(report.get(key),sort_keys=True)!=json.dumps(result.get(key),sort_keys=True):
            raise ValueError('cached IR result differs: '+key)
    passed=all(result['checks'].values())
    if report.get('passed') is not passed: raise ValueError('cached IR verdict differs')
    return {'schema_version':1,'complete':True,'passed':passed,**{k:v for k,v in result.items() if k!='paired_voltages'},
            'input_sha256':dict(expected_inputs),'artifacts':dict(report['artifacts'])}


def local_run(argv, cwd, env, timeout, log):
    start=time.monotonic()
    timed_out=False
    try:
        process=subprocess.run(argv,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
        rc,raw=process.returncode,process.stdout
    except subprocess.TimeoutExpired as error:
        rc,raw,timed_out=-1,error.stdout or b'',True
    with Path(log).open('xb') as f: f.write(raw)
    return {'argv':[str(x) for x in argv],'returncode':rc,'timed_out':timed_out,
            'elapsed_s':time.monotonic()-start,'log':str(log),'log_sha256':digest(raw)},raw.decode(errors='replace')


def measure(inputs, policy_path, output, *, run_command=local_run, env=None, timeout=3600):
    inputs={k:Path(v) for k,v in inputs.items()}
    if set(inputs)!=set(INPUT_KEYS): raise ValueError('wrong IR input members')
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    if (output/'result.json').exists(): raise ValueError('IR output already exists')
    policy_path=Path(policy_path)
    policy=policy_valid(parse_json(policy_path.read_bytes()))
    hashes={k:file_sha(v) for k,v in inputs.items()}
    hashes['ir_policy']=file_sha(policy_path)
    activity=parse_json(inputs['activity_result'].read_bytes())
    if (activity.get('passed') is not True or activity.get('complete') is not True
            or activity.get('vcd_sha256')!=hashes['vcd'] or activity.get('scope')!=policy['dut_scope']
            or activity['clock']['expected_period_ns']!=policy['activity_period_ns']):
        raise ValueError('IR requires the matching verified activity window')
    for source,name in ((policy_path,'ir_policy.json'),(inputs['reference_power'],'input_reference_power.json'),
                        (inputs['activity_result'],'input_activity_result.json')):
        with source.open('rb') as src,(output/name).open('xb') as dst: shutil.copyfileobj(src,dst)
    for rail in ('VDD','VSS'):
        with (output/(rail+'.loc')).open('xb') as f:
            f.write(location_lines(policy['sources'][rail]))
    environment={k:v for k,v in (env or os.environ).items() if k in ('PATH','LD_LIBRARY_PATH','LANG','LC_ALL','TMPDIR','HOME')}
    environment.update({'IC_ATLAS_IR_'+k.upper():str(v) for k,v in inputs.items()})
    environment.update(IC_ATLAS_IR_TOP=policy['top'],IC_ATLAS_IR_OUTPUT=str(output),
        IC_ATLAS_IR_SCOPE=policy['dut_scope'].replace('.','/'),IC_ATLAS_IR_LOAD_SCALE='1.0',
        OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    module=Path(__file__).resolve().parent
    sources=source_identities()
    for name in SOURCE_FILES:
        with (module/name).open('rb') as src,(output/name).open('xb') as dst: shutil.copyfileobj(src,dst)
    execution,text=run_command([OPENROAD,'-no_init','-exit',str((output/'static_ir.tcl').resolve())],
                               output,environment,timeout,output/'openroad.log')
    execution=dict(execution,log='openroad.log',source_sha256=sources)
    result={'schema_version':1,'complete':False,'passed':False,'input_sha256':hashes,
            'execution':execution,'checks':{},'metrics':{},'errors':[]}
    try:
        execution_valid(execution,sources)
        if any(file_sha(output/name)!=value for name,value in sources.items()): raise ValueError('IR source changed')
        analyzed=(analyze_raw(lambda name:(output/name).read_bytes(),policy) if execution['returncode']==0
                  else analyze_contact_rejection(lambda name:(output/name).read_bytes(),policy))
        if 'paired_voltages' in analyzed:
            pairs=analyzed.pop('paired_voltages')
            with (output/'paired_voltage.tsv').open('x',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(pairs[0]),delimiter='\t',lineterminator='\n')
                writer.writeheader();writer.writerows(pairs)
        result.update(complete=True,passed=all(analyzed['checks'].values()),**analyzed)
    except (OSError,ValueError,KeyError,TypeError) as error:
        result['errors'].append(str(error))
    if hashes!={**{k:file_sha(v) for k,v in inputs.items()},'ir_policy':file_sha(policy_path)}:
        result.update(complete=False,passed=False)
        result['errors'].append('IR inputs changed')
    ignored={'result.json','intent.json','outer_execution.json','stdout.log','stderr.log'}
    result['artifacts']={p.name:{'sha256':file_sha(p),'bytes':p.stat().st_size} for p in output.iterdir()
                         if p.is_file() and p.name not in ignored}
    with (output/'result.json').open('x') as f: json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--policy',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--container-inputs',action='store_true')
    args=parser.parse_args()
    config=parse_json(args.inputs.read_bytes())
    paths=config['paths']
    if args.container_inputs: paths={k:'/input/'+Path(v).name for k,v in paths.items()}
    result=measure(paths,args.policy,args.output)
    print(json.dumps({k:result[k] for k in ('complete','passed','metrics','errors')}))
    raise SystemExit(0 if result['complete'] else 2)
