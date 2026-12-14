"""Private recorded step-transport adapter candidate for common-owner review.

The installed comparator's replay() decides the case. This module supplies only
its original step transport from a complete already-recorded native execution.
"""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path

def sha(path):
    with Path(path).open('rb')as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value

def compare_step_recorded(observed,interface,rows,reference_path,reference_format,
                          functional_case_id,expected_comparator_sha256,*,
                          comparator_path,decoder_path,expected_decoder_sha256,
                          runtime_receipt,strict=True,return_case_result=False):
    if type(strict)is not bool or type(return_case_result)is not bool:
        raise ValueError('alignment mode must be Boolean')
    if not strict and not return_case_result:
        raise ValueError('nonstrict F alignment must return the original case result')
    comparator_path=Path(comparator_path).resolve(strict=True)
    decoder_path=Path(decoder_path).resolve(strict=True)
    if sha(comparator_path)!=expected_comparator_sha256 or sha(decoder_path)!=expected_decoder_sha256:
        raise RuntimeError('original comparator or original independent decoder differs')
    comparison=module(comparator_path,'_fixed_original_step_comparator')
    decoder=module(decoder_path,'_fixed_original_step_trace_reader')
    for fn,path in [(comparison.replay,comparator_path),(decoder.trace_rows,decoder_path)]:
        if Path(fn.__code__.co_filename).resolve()!=path:
            raise RuntimeError('original function import identity changed')
    reference_path=Path(reference_path).resolve(strict=True)
    inputs=[name for name in interface['inputs']if name!='clk']
    trace={'file':reference_path.name,'format':reference_format,'cycles':len(rows),
           'sha256':sha(reference_path)}
    original=list(decoder.trace_rows(reference_path.parent,trace,interface,input_pins=inputs))
    if len(original)!=len(rows)or any(tuple(map(list,a))!=tuple(map(list,b))for a,b in zip(original,rows)):
        raise RuntimeError('native input rows differ from original complete functional case')
    observed=Path(observed).resolve(strict=True)
    raw=observed.read_text().splitlines()
    if len(raw)!=len(rows)or not raw:
        raise RuntimeError('native observation does not cover the complete original case')
    if runtime_receipt.get('format')!='chip-direct-netlist-cycle-execution-v1' or \
       runtime_receipt.get('exit_code')!=0 or runtime_receipt.get('timed_out')is not False or \
       runtime_receipt.get('cleanup_errors')!=[] or \
       runtime_receipt.get('original_complete_input_rows')!=len(rows):
        raise RuntimeError('complete successful original native case receipt is required')
    output=runtime_receipt.get('output',{})
    if Path(output.get('path','')).resolve()!=observed or output.get('sha256')!=sha(observed):
        raise RuntimeError('native receipt identifies different sampled output')
    outputs=[]
    for line in raw:
        words=line.lower().split()
        if len(words)!=len(interface['outputs']):raise RuntimeError('native output schema changed')
        values={}
        for(name,width),word in zip(interface['outputs'].items(),words):
            if len(word)!=width or set(word)-set('01xz'):raise RuntimeError('invalid native four-state output')
            values[name]=word if set(word)&set('xz')else int(word,2)
        outputs.append(values)

    class RecordedStepSim:
        def __init__(self):
            self.cycles=0
            self.deadline=None
        def step(self,values):
            if self.cycles>=len(rows)or values!=list(rows[self.cycles][0]):
                raise RuntimeError('original comparator input order differs from native execution')
            value=outputs[self.cycles];self.cycles+=1
            return value

    transport=RecordedStepSim()
    result=comparison.replay(transport,reference_path.parent,trace,inputs,interface['outputs'])
    if type(result.get('passed'))is not bool or result.get('cycles')!=transport.cycles:
        raise RuntimeError('original comparator returned inconsistent case completion')
    if result['passed']:
        if transport.cycles!=len(rows):raise RuntimeError('passed comparator did not consume every native sample')
    elif not 1<=transport.cycles<=len(rows):
        raise RuntimeError('failed comparator returned invalid early-stop count')
    if strict and not result['passed']:
        raise RuntimeError('native mapped replay differs from original oracle-defined outputs')
    if sha(comparator_path)!=expected_comparator_sha256 or sha(decoder_path)!=expected_decoder_sha256:
        raise RuntimeError('original comparator/decoder changed during alignment')
    tree=ast.parse(comparator_path.read_text())
    replay=next(node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name=='replay')
    bits=sum(fields[2*i+1].bit_count()for _,fields in original for i in range(len(interface['outputs'])))
    summary={'functional_case_id':functional_case_id,'samples':len(rows),
        'native_full_case_completed':True,'comparator_samples':transport.cycles,
        'oracle_defined_bits':bits,'defined_bits_compared':bits if result['passed']else None,
        'cycle_exact':True,'comparator_sha256':expected_comparator_sha256,
        'comparator_path':str(comparator_path),'comparator_locator':'replay',
        'comparator_function_source_sha256':hashlib.sha256(ast.get_source_segment(comparator_path.read_text(),replay).encode()).hexdigest(),
        'comparator_decoder_bindings':{'trace_io':{'path':str(decoder_path),'sha256':expected_decoder_sha256}},
        'original_function_executed_unmodified':True,'reference_sha256':trace['sha256'],
        'output_trace_sha256':sha(observed),'output_trace_path':str(observed)}
    if return_case_result:summary['case_result']=result
    return summary
