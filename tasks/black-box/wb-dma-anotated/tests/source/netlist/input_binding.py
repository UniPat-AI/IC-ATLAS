"""Read-only proof that the compiled cycle TB consumed every original input.

This validates transport encoding; expected output values and pass decisions
remain the unchanged original comparator's responsibility.
"""
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path

CYCLE_SHA='2ee65059404406d228c565d58cf6a6dfbc313b03b2963e8a4b8de3a1174d20f4'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):h.update(block)
    return h.hexdigest()


def checked(ref):
    path=Path(ref['path']).resolve(strict=True)
    if sha(path)!=ref['sha256']:raise ValueError('actual transport/independent source changed: '+str(path))
    return path


def load(ref,name):
    path=checked(ref);spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value


def verify_cycle_input(execution_ref,binding_ref,interface_ref,decoder_ref,
                       gold_ref,trace_format,cycle_runtime_ref,*,clock_port='clk'):
    """All refs and trace format come from trusted original registry/config.

    The independent interface JSON must retain the original declared port
    ordering, not a reserialized sorted interface taken from the execution.
    The decoder is the pinned original trace_rows, not a candidate parser.
    """
    if cycle_runtime_ref['sha256']!=CYCLE_SHA:raise ValueError('unsupported compiled cycle protocol')
    cycle=load(cycle_runtime_ref,'_fixed_input_cycle_source')
    decoder=load(decoder_ref,'_independent_original_trace_decoder')
    if Path(decoder.trace_rows.__code__.co_filename).resolve()!=checked(decoder_ref):
        raise ValueError('independent input decoder import identity changed')
    execution=json.loads(checked(execution_ref).read_text())
    binding=json.loads(checked(binding_ref).read_text())
    interface=json.loads(checked(interface_ref).read_text());cycle.interface_schema(interface,clock_port)
    if execution.get('producer_source_sha256')!=CYCLE_SHA or execution.get('public_input_initialization')!='static_zero_declarations_before_initial_processes' or execution.get('fall_boundary_policy')!='same_active_group_as_following_row_input_assignment':raise ValueError('actual static public-input/active-group profile differs')
    if execution.get('format')!='chip-direct-netlist-cycle-execution-v1' or execution.get('exit_code')!=0 or execution.get('timed_out')is not False or execution.get('cleanup_errors')!=[]:
        raise ValueError('complete successful actual cycle production required')
    if checked(execution['compiled_model'])!=checked(binding['compiled_model']) or checked(execution['compile_receipt'])!=checked(binding['compiler_receipt']):
        raise ValueError('actual input transport belongs to another functional compilation')
    compiler=json.loads(checked(binding['compiler_receipt']).read_text())
    expected_tb=hashlib.sha256(cycle.testbench(interface,clock_port).encode()).hexdigest()
    if not any(item.get('sha256_before')==expected_tb and item.get('sha256_after')==expected_tb and sha(item['path'])==expected_tb for step in compiler.get('steps',[compiler]) for item in step['inputs']):
        raise ValueError('actual compiled testbench has different packing/clock/sample protocol')
    gold=checked(gold_ref);inputs=[p for p in interface['inputs'] if p!=clock_port]
    metadata=dict(file=gold.name,format=trace_format,sha256=gold_ref['sha256'],cycles=execution['original_complete_input_rows'])
    kwargs={'input_pins':inputs} if 'input_pins' in inspect.signature(decoder.trace_rows).parameters else {}
    rows=decoder.trace_rows(gold.parent,metadata,interface,**kwargs)
    stimulus=checked(execution['stimulus']);count=0
    width=sum(interface['inputs'][p] for p in inputs)
    with stimulus.open('r',encoding='ascii') as stream:
        for values,_ in rows:
            line=stream.readline()
            word=line.strip()
            if not word or set(word)-set('0123456789abcdef') or len(values)!=len(inputs):
                raise ValueError('invalid/incomplete actual packed stimulus')
            actual=int(word,16);expected=0
            for name,value in zip(inputs,values):
                bits=interface['inputs'][name]
                if type(value)is not int or not 0<=value<2**bits:raise ValueError('invalid independent original input')
                expected=(expected<<bits)|value
            if actual>=2**width or actual!=expected:
                raise ValueError('actual consumed full input differs at original row '+str(count))
            count+=1
        if stream.read():raise ValueError('extra actual consumed input rows')
    if count!=execution['original_complete_input_rows']:raise ValueError('actual consumed input is partial')
    for ref in (execution_ref,binding_ref,interface_ref,decoder_ref,gold_ref,cycle_runtime_ref,execution['stimulus']):checked(ref)
    return dict(format='chip-direct-netlist-cycle-input-binding-v1',qualified=True,
        actual_stimulus=execution['stimulus'],original_reference=gold_ref,rows=count,
        interface=interface_ref,decoder=decoder_ref,cycle_runtime=cycle_runtime_ref,
        compiled_testbench_sha256=expected_tb,checker_sha256=sha(__file__),
        public_input_initialization='static_zero_declarations_before_initial_processes',fall_boundary_policy='same_active_group_as_following_row_input_assignment',
        scope='Exact complete decoded input words and actual compiled packing/protocol; no output comparison or numeric P algorithm.')
