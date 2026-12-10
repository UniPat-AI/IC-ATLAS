"""Validate original events and compare reference-defined bits at each original read."""
import gzip
import hashlib
from pathlib import Path
import time
from iverilog_binary_sim import CandidateSimulationError,EventSimulation,schema,sha


def replay(executable,interface,trace,case,*,diagnostic_directory=None,simulation_options=None,deadline=None):
    """deadline: time.monotonic() value after which the remaining events of this case are not
    simulated and the case fails (the whole replay must end before the verifier deadline)."""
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
                    if len(word)!=width or set(word)-set('01' if op=='D' else '01x'):raise ValueError('private trace has invalid bits')
                    values[pin]=int(word,2) if 'x' not in word else word
                timestamp=int(timestamp)
                if not last<=timestamp<=EventSimulation.MAX_TIME_FS:raise ValueError('invalid private event time')
                if trace_samples==trace_drives==0 and op!='D':raise ValueError('explicit initial input row required')
                last=timestamp;actual=None
                if failure is None and deadline is not None and time.monotonic()>=deadline:
                    failure=dict(kind='CandidateSimulationError',reason='replay time budget exhausted',time_fs=timestamp,sample=trace_samples)
                    if sim is not None:sim.close();sim=None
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
                for pin,value in values.items():
                    width=interface['outputs'][pin]
                    expected_bits=format(value,'0%db'%width) if type(value)is int else value
                    got=actual[pin]
                    actual_bits=format(got,'0%db'%width) if type(got)is int else got
                    defined_bits+=sum(bit in '01' for bit in expected_bits)
                    if any(want in '01' and want!=seen for want,seen in zip(expected_bits,actual_bits)):
                        differences[pin]=dict(expected=value,actual=got)
                for pin in differences:differing[pin]=differing.get(pin,0)+1
                if differences and len(first)<1:first.append(dict(sample=trace_samples,time_fs=timestamp,pins=differences))
    finally:
        if sim is not None:sim.close()
    if digest.hexdigest()!=case['uncompressed_sha256']:raise ValueError('private uncompressed trace binding mismatch')
    if trace_samples!=case['samples']or trace_drives!=case['drives']or not trace_samples:raise ValueError('private event coverage binding mismatch')
    return dict(name=case['name'],passed=not differing and failure is None,samples=samples,drives=drives,
        trace_samples=trace_samples,trace_drives=trace_drives,compared_binary_bits=defined_bits,
        differing_samples_by_port=differing,first_mismatches=first,candidate_execution_error=failure,elapsed_seconds=time.time()-began)
