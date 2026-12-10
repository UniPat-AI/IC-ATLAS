"""Bound real-pin asynchronous-reset regression, using the accepted core graph."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import time

import verify
from qualify_trace import qualify_line

CASE_ID = 'reset_while_valid_before_next_edge'
INPUTS = Path('/opt/grader/auxiliary_inputs')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def metadata(root=INPUTS):
    spec = json.loads((root/'case.json').read_text())
    for name, digest in spec['files'].items():
        if sha(root/name) != digest:
            raise RuntimeError('changed asynchronous-reset artifact: '+name)
    rows = (root/'input.rchh').read_text().splitlines()
    if len(rows) != spec['rows'] or any(not re.fullmatch('[01] [01] [0-9a-f]{2}', row) for row in rows):
        raise RuntimeError('invalid asynchronous-reset stimulus')
    # Hash actual ordered pin events and sample schedule, without case-name salt.
    context = spec['event_context']
    h = hashlib.sha256()
    h.update(canonical({'domain':'chip-ram-boundary-ordered-events-sha256-v1',
        'configuration_context_sha256':hashlib.sha256(canonical(context)).hexdigest()})+b'\n')
    for event in context['initial_events']:
        h.update(canonical(event)+b'\n')
    for index, row in enumerate(rows):
        rst, ce, value = row.split()
        start = (index+1)*10_000_000
        for event in [
            {'op':'drive','time_fs':start,'assignments':[['clk','0'],['rst',rst],['input1',ce],['input0',format(int(value,16),'08b')]]},
            {'op':'sample','time_fs':start+4_000_000,'outputs':'functional_outputs_and_SRAM_requests'},
            {'op':'drive','time_fs':start+5_000_000,'assignments':[['clk','1']]},
            {'op':'sample','time_fs':start+9_000_000,'outputs':'SRAM_requests'},
        ]:
            h.update(canonical(event)+b'\n')
    h.update(canonical({'op':'end','time_fs':(len(rows)+1)*10_000_000})+b'\n')
    if h.hexdigest() != spec['canonical_stimulus_sha256']:
        raise RuntimeError('asynchronous-reset event identity changed')
    expected = (root/'gold.expected').read_bytes().splitlines()
    if len(expected) != len(rows) or sum(x.count(b'0')+x.count(b'1') for x in expected) != spec['oracle_defined_bits']:
        raise RuntimeError('asynchronous-reset gold denominator changed')
    return spec


def run(report, work, profile):
    spec = metadata()
    record = {'name':CASE_ID, 'passed':False, 'evaluated':True,
        'canonical_stimulus_sha256':spec['canonical_stimulus_sha256'],
        'cycles':spec['cycles'], 'samples':spec['rows']}
    if report.get('status') != 'graded':
        record['failure'] = 'candidate_not_accepted'
        return record
    accepted = report['submitted_netlist_binding']
    core = Path(accepted['artifacts']['functional.v']['path'])
    if sha(core) != accepted['functional_netlist_sha256']:
        raise RuntimeError('accepted core changed before auxiliary replay')
    work.mkdir(mode=0o755)
    text = core.read_text()
    prefix = '_cpb_async_'+sha(core)[:16]
    while prefix in text:
        prefix += '_'
    # Internal fixture names cannot constrain candidate module hierarchy.
    rename = {'chip':prefix+'_chip','sram_dp':prefix+'_ram','tb':prefix+'_tb'}
    for name in ['chip.v','sram_dp.v','async_tb.v']:
        source = (INPUTS/name).read_text()
        source = re.sub(r'\b(?:chip|sram_dp|tb)\b', lambda m:rename[m[0]], source)
        (work/name).write_text(source)
    shutil.copyfile(core, work/'functional.v')
    shutil.copyfile('/fixed-model/cells.v', work/'cells.v')
    if sha(work/'cells.v') != spec['official_cells_sha256']:
        raise RuntimeError('auxiliary replay model differs from official cells')
    shutil.copyfile(INPUTS/'input.rchh',work/'input.rchh')
    for path in work.iterdir():
        path.chmod(0o644)
    os.chown(work,1002,1002)
    sources = ['functional.v','cells.v','chip.v','sram_dp.v','async_tb.v']
    before = {name:sha(work/name) for name in sources+['input.rchh']}
    argv = ['/usr/bin/iverilog','-g2012','-gno-specify','-DTETRAMAX','-s',rename['tb'],'-o','sim.vvp',*sources]
    start = time.monotonic()
    code, output, _ = verify.run_bounded(argv,cwd=work,uid=1002,
        timeout=profile['compile']['wall_sec'],memory=profile['compile']['memory_bytes'],merge_output=True)
    (work/'compile.log').write_bytes(output)
    receipt = {'argv':argv,'cwd':str(work),'uid':1002,'exit_code':code,
        'source_hashes':before,'accepted_functional_core_sha256':sha(core),
        'compiler_sha256':sha('/usr/bin/iverilog'),'runtime_sha256':sha('/usr/bin/vvp'),
        'official_cells_sha256':spec['official_cells_sha256'],
        'candidate_logic_modified':False,'fixture_names_only_renamed':rename}
    if code != 0 or not (work/'sim.vvp').is_file():
        (work/'compile-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        raise RuntimeError('accepted core auxiliary compilation failed')
    receipt['model_sha256'] = sha(work/'sim.vvp')
    argv = ['/usr/bin/vvp','-n','sim.vvp','+stim=input.rchh','+out=actual.raw']
    code, output, _ = verify.run_bounded(argv,cwd=work,uid=1002,
        timeout=profile['replay']['case_wall_sec'],memory=profile['compile']['memory_bytes'],merge_output=True)
    (work/'run.log').write_bytes(output)
    receipt['run'] = {'argv':argv,'exit_code':code,'seconds':time.monotonic()-start}
    if any(sha(work/name) != digest for name,digest in before.items()) or sha(core) != accepted['functional_netlist_sha256']:
        raise RuntimeError('auxiliary replay mutated a source')
    (work/'compile-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    record['execution_receipt'] = {'path':str(work/'compile-receipt.json'),'sha256':sha(work/'compile-receipt.json')}
    trace = work/'actual.qualified'
    if code != 0 or not (work/'actual.raw').is_file():
        record['failure'] = 'simulation'
        return record
    raw = (work/'actual.raw').read_bytes().splitlines()
    if len(raw) != spec['rows']:
        record['failure'] = 'trace_length'
        return record
    rows = [b' '.join(qualify_line(line).split()[:43]) for line in raw]
    trace.write_bytes(b'\n'.join(rows)+b'\n')
    gold = (INPUTS/'gold.expected').read_bytes().splitlines()
    mismatches = sum(a in b'01' and a != b for left,right in zip(gold,rows) for a,b in zip(left,right))
    record.update(passed=mismatches==0, defined_bit_mismatches=mismatches,
        output_trace_path=str(trace),output_trace_sha256=sha(trace),
        accepted_functional_core_sha256=sha(core))
    return record
