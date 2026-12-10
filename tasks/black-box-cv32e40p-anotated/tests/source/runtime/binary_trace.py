"""Validate all frozen events and score complete cases on Icarus hardware."""
import gzip
import hashlib
from pathlib import Path
import time
from iverilog_binary_sim import CandidateSimulationError,EventSimulation,schema,sha


def compare_word(expected, actual, width):
    """Only reference-known bits count; candidate unknowns cannot mask a mismatch."""
    if not isinstance(expected,str) or len(expected)!=width or set(expected)-set('01x'):
        raise ValueError('invalid private expected output word')
    if type(actual) is int:
        if not 0<=actual<(1<<width):raise ValueError('runtime output value outside its declared width')
        actual=format(actual,'0%db'%width)
    if not isinstance(actual,str) or len(actual)!=width or set(actual)-set('01xz'):
        raise ValueError('invalid runtime output word')
    known=sum(bit in '01' for bit in expected)
    return any(want in '01' and want!=seen for want,seen in zip(expected,actual)),known


def replay(executable,interface,trace,case,*,diagnostic_directory=None,simulation_options=None):
    interface=schema(interface);trace=Path(trace)
    if sha(trace)!=case['compressed_sha256']:raise ValueError('private event trace binding mismatch')
    began=time.time();digest=hashlib.sha256();sim=None;failure=None
    samples=drives=trace_samples=trace_drives=0;defined_bits=0;last=0;differing={};first=[]
    try:
        with gzip.open(trace,'rb')as f:
            for raw in f:
                digest.update(raw);op,timestamp,*bits=raw.decode('ascii').split()
                if op not in ['D','R']:raise ValueError('invalid private event operation')
                pins=interface['inputs'if op=='D'else'outputs']
                if len(bits)!=len(pins):raise ValueError('invalid private event pin count')
                values={}
                for(pin,width),word in zip(pins.items(),bits):
                    if len(word)!=width or set(word)-set('01' if op=='D' else '01x'):raise ValueError('private trace contains invalid bits')
                    values[pin]=int(word,2) if op=='D' else word
                timestamp=int(timestamp)
                if not last<=timestamp<=EventSimulation.MAX_TIME_FS:raise ValueError('invalid private event time')
                if trace_samples==trace_drives==0 and op!='D':raise ValueError('explicit initial input row required')
                last=timestamp;actual=None
                if failure is None:
                    try:
                        if sim is None:sim=EventSimulation(executable,interface,values,
                            diagnostic_directory=diagnostic_directory,**(simulation_options or {}))
                        sim.advance_fs(timestamp-sim.time_fs)
                        if op=='D':sim.drive(values);drives+=1
                        else:actual=sim.read()['outputs'];samples+=1
                    except CandidateSimulationError as error:
                        failure=dict(kind=type(error).__name__,reason=str(error),time_fs=timestamp,sample=trace_samples)
                        if sim is not None:sim.close();sim=None
                if op=='D':trace_drives+=1;continue
                trace_samples+=1
                if actual is None:continue
                differences={}
                for pin,word in values.items():
                    mismatch,known=compare_word(word,actual[pin],interface['outputs'][pin])
                    defined_bits+=known
                    if mismatch:differences[pin]=dict(expected=word,actual=actual[pin])
                for pin in differences:differing[pin]=differing.get(pin,0)+1
                if differences and len(first)<8:first.append(dict(sample=trace_samples,time_fs=timestamp,pins=differences))
    finally:
        if sim is not None:
            try:sim.close()
            except CandidateSimulationError as error:
                if failure is None:failure=dict(kind=type(error).__name__,reason=str(error),time_fs=last,sample=trace_samples)
    if digest.hexdigest()!=case['uncompressed_sha256']:raise ValueError('private uncompressed trace binding mismatch')
    if trace_samples!=case['samples']or trace_drives!=case['drives']or not trace_samples:raise ValueError('private event coverage binding mismatch')
    return dict(name=case['name'],passed=not differing and failure is None,samples=samples,drives=drives,
        trace_samples=trace_samples,trace_drives=trace_drives,compared_binary_bits=defined_bits,
        differing_samples_by_port=differing,first_mismatches=first,candidate_execution_error=failure,elapsed_seconds=time.time()-began)
