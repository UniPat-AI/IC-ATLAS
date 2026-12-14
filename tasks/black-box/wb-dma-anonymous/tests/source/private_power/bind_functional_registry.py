"""Bind an independent final-F registry to the actual complete functional report.

Verifier-only: recomputes canonical F inputs from every original gold trace,
using the sole shared canonicalizer, without consulting the power plan.
"""
import gzip
import hashlib
import json
from pathlib import Path

from canonical_input import canonical_full_input,policy_sha256
from integrity_trace_io import trace_rows
from ppa_scoring import validate_functional_workload_evidence,functional_workload_evidence_from_report

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bind_report(report):
    if report.get('score') != 1 or report.get('passed') != report.get('total'):
        return
    entry = json.loads(Path('/tests/entry.json').read_text())
    registry_path = HERE/'functional-workload-evidence.json'
    registry = json.loads(registry_path.read_text())
    facts,_ = validate_functional_workload_evidence(registry,entry['case_ids'],['default'])
    if registry['canonical_stimulus_policy_sha256'] != policy_sha256():
        raise ValueError('actual F canonicalizer policy differs from independent registry')
    if registry['oracle_comparator_sha256'] != sha(Path('/opt/chip/cycletrace.py')):
        raise ValueError('actual F comparator differs from independent oracle registry')
    suite = json.loads(Path('/opt/grader/cases.json').read_text())
    if [case['name'] for case in suite] != entry['case_ids']:
        raise ValueError('actual fixed F manifest differs from trusted entry denominator')
    configuration = json.loads((HERE/'canonical-configuration.json').read_text())
    interface = json.loads((HERE/'interface.json').read_text())
    inputs = [name for name in interface['inputs'] if name != interface['clock']]
    outputs = interface['outputs']
    for case in suite:
        fact = facts[case['name']]
        trace = case['trace']
        source = Path('/opt/grader')/trace['file']
        if sha(source) != trace['sha256'] or fact['oracle_gold_sha256'] != trace['sha256']:
            raise ValueError('actual complete F oracle gold differs from registry')
        canonical = canonical_full_input(source,configuration=configuration,
            configuration_id='default',input_format='functional_trace',case_id=case['name'])
        if canonical != fact['canonical_stimulus_sha256'] or trace['cycles'] != fact['samples']:
            raise ValueError('actual complete F inputs/sample count differ from registry')
        bits = 0
        for _,fields in trace_rows(source.parent,dict(trace,file=source.name),interface,input_pins=inputs):
            bits += sum(fields[2*index+1].bit_count() for index in range(len(outputs)))
        if bits != fact['oracle_defined_bits']:
            raise ValueError('actual complete F oracle-defined compared-bit count differs')
    report['ppa_functional_workload_evidence_sha256'] = sha(registry_path)
    functional_workload_evidence_from_report(report,registry,entry['case_ids'],sha(registry_path),
        expected_configuration_ids=['default'])
